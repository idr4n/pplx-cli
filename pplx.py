#!/usr/bin/env python3

"""
Perplexity CLI with conversation context and file support
Usage:
    pplx "Your question"                           # New conversation
    pplx --continue "Your question"                # Continue conversation
    pplx file.pdf "Question about this file"       # Analyze file
    pplx file1.pdf file2.py "Compare these"        # Multiple files
    pplx file.pdf -e                               # Write query in $EDITOR about file
    pplx --clear                                   # Clear history
    pplx -y                                        # Copy last message to clipboard
    pplx -Y                                        # Copy conversation to clipboard
    pplx -E                                        # View conversation in $EDITOR
    pplx -e                                        # Write query in $EDITOR
    pplx -p                                        # Print last message (with glow)
    pplx -P                                        # Print conversation (with glow)
"""

import argparse
import json
import os
import base64
import mimetypes
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional, List
from openai import OpenAI

# Optional: LlamaIndex for advanced memory management
try:
    from llama_index.core.memory import ChatSummaryMemoryBuffer
    from llama_index.core.llms import ChatMessage

    LLAMA_INDEX_AVAILABLE = True
except ImportError:
    LLAMA_INDEX_AVAILABLE = False
    ChatSummaryMemoryBuffer = None  # type: ignore
    ChatMessage = None  # type: ignore

API_KEY = os.getenv("PERPLEXITY_API_KEY", "INSERT_YOUR_API_KEY_HERE")
SESSION_FILE = Path.home() / ".pplx_session.json"
ARCHIVE_DIR = Path.home() / ".pplx_archive"
MODEL = "sonar-pro"
TOKEN_LIMIT = 3000
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

# Initialize mimetypes
mimetypes.init()

# Common text-based extensions that might not be in mimetypes db
TEXT_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".rs",
    ".go",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".php",
    ".rb",
    ".swift",
    ".kt",
    ".scala",
    ".sh",
    ".bash",
    ".zsh",
    ".fish",
    ".vim",
    ".lua",
    ".r",
    ".sql",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".md",
    ".rst",
    ".tex",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".html",
    ".xml",
    ".svg",
    ".json",
    ".jsonl",
    ".csv",
    ".tsv",
    ".log",
    ".env",
    ".gitignore",
    ".dockerfile",
}


def copy_to_clipboard(text: str) -> bool:
    """Copy text to clipboard using available tool"""
    # Try common clipboard tools in order of preference
    clipboard_tools = [
        ["wl-copy"],  # Wayland
        ["xclip", "-selection", "clipboard"],  # X11
        ["xsel", "--clipboard", "--input"],  # X11 alternative
    ]

    for tool in clipboard_tools:
        try:
            result = subprocess.run(
                tool,
                input=text.encode("utf-8"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=5,
            )
            if result.returncode == 0:
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue

    return False


def open_in_editor(content: str = "", readonly: bool = False) -> Optional[str]:
    """Open content in $EDITOR and return edited content"""
    editor = os.getenv("EDITOR", "nano")

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as f:
        f.write(content)
        temp_path = f.name

    try:
        # Open editor
        subprocess.run([editor, temp_path], check=True)

        # Read back content
        with open(temp_path, "r", encoding="utf-8") as f:
            edited_content = f.read()

        return edited_content

    except subprocess.CalledProcessError:
        print(f"❌ Error opening editor: {editor}")
        return None
    finally:
        # Clean up temp file
        Path(temp_path).unlink(missing_ok=True)


def format_conversation(messages: list[dict[str, str]]) -> str:
    """Format conversation history as readable text"""
    lines = []
    for msg in messages:
        role = msg.get("role", "")
        content = msg.get("content", "")

        # Skip system messages in output
        if role == "system":
            continue

        # Format user and assistant messages
        if role == "user":
            lines.append(f"User: {content}")
        elif role == "assistant":
            lines.append(f"Assistant: {content}")

        lines.append("")  # Empty line between messages

    return "\n".join(lines).strip()


def render_markdown(text: str, use_glow: bool = True) -> None:
    """Render markdown text using glow if available, else plain print"""
    if not use_glow:
        print(text)
        return

    try:
        # Try to use glow for pretty markdown rendering
        import shutil

        terminal_width = shutil.get_terminal_size().columns
        result = subprocess.run(
            ["glow", "-s", "dark", "-w", str(min(terminal_width, 100))],
            input=text.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
        if result.returncode == 0:
            print(result.stdout.decode("utf-8"), end="")
        else:
            # Glow failed, fall back to plain print
            print(text)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        # Glow not installed or timeout, fall back to plain print
        print(text)


def format_citations(search_results: Optional[List[dict]]) -> str:
    """Format search results/citations as a markdown list"""
    if not search_results or len(search_results) == 0:
        return ""

    lines = ["\n## 📚 Sources\n"]
    for i, result in enumerate(search_results, 1):
        title = result.get("title", "Untitled")
        url = result.get("url", "")
        # Some responses may include date
        date = result.get("date", "")

        if date:
            lines.append(f"[{i}] **{title}** ({date})")
        else:
            lines.append(f"[{i}] **{title}**")

        if url:
            lines.append(f"    {url}")
        lines.append("")

    return "\n".join(lines)


class ConversationManager:
    def __init__(self, session_file: Path, use_llama: bool = False):
        self.session_file = session_file
        self.use_llama = use_llama and LLAMA_INDEX_AVAILABLE
        self.client = OpenAI(api_key=API_KEY, base_url="https://api.perplexity.ai")
        self.memory: Optional[Any] = None

        if self.use_llama:
            self.memory = self._init_llama_memory()
        elif use_llama and not LLAMA_INDEX_AVAILABLE:
            print(
                "⚠ LlamaIndex not installed. Install with: pip install llama-index-core"
            )
            print("  Falling back to simple mode\n")

    def _init_llama_memory(self) -> Any:
        """Initialize LlamaIndex memory with summarization"""
        if (
            not LLAMA_INDEX_AVAILABLE
            or ChatSummaryMemoryBuffer is None
            or ChatMessage is None
        ):
            return None

        if self.session_file.exists():
            with open(self.session_file, "r") as f:
                data = json.load(f)

            memory = ChatSummaryMemoryBuffer.from_defaults(
                token_limit=TOKEN_LIMIT, chat_store_key="conversation"
            )

            for msg in data.get("messages", []):
                memory.put(ChatMessage(role=msg["role"], content=msg["content"]))

            return memory
        else:
            return ChatSummaryMemoryBuffer.from_defaults(
                token_limit=TOKEN_LIMIT, chat_store_key="conversation"
            )

    def detect_mime_type(self, file_path: Path) -> str:
        """Detect MIME type for a file"""
        suffix = file_path.suffix.lower()

        # Check if it's a known text extension
        if suffix in TEXT_EXTENSIONS:
            return "text/plain"

        # Try to guess from extension
        mime_type, _ = mimetypes.guess_type(str(file_path))

        if mime_type:
            return mime_type

        # Default to text/plain for unknown extensions
        # Perplexity can handle most text-based files
        return "text/plain"

    def encode_file(self, file_path: Path) -> Optional[tuple[str, str, bool]]:
        """Encode file to base64 and return (base64_data, mime_type, is_image)"""
        try:
            file_size = file_path.stat().st_size

            if file_size > MAX_FILE_SIZE:
                print(
                    f"❌ Error: {file_path.name} size ({file_size / 1024 / 1024:.1f}MB) exceeds 50MB limit"
                )
                return None

            mime_type = self.detect_mime_type(file_path)
            is_image = mime_type.startswith("image/")

            with open(file_path, "rb") as f:
                file_bytes = f.read()
                encoded = base64.b64encode(file_bytes).decode("utf-8")
                return (encoded, mime_type, is_image)

        except Exception as e:
            print(f"❌ Error reading {file_path.name}: {e}")
            return None

    def load_history(self) -> list[dict[str, str]]:
        """Load conversation history"""
        if self.session_file.exists():
            with open(self.session_file, "r") as f:
                data = json.load(f)
                return data.get("messages", [])
        return []

    def save_history(
        self, history: list[dict[str, str]], metadata: Optional[dict[str, Any]] = None
    ) -> None:
        """Save conversation history with metadata"""
        data = {"messages": history, "metadata": metadata or {}}
        with open(self.session_file, "w") as f:
            json.dump(data, f, indent=2)

    def clear_history(self) -> None:
        """Clear conversation history"""
        if self.session_file.exists():
            self.session_file.unlink()
        print("✓ Conversation history cleared")

    def archive_conversation(self) -> None:
        """Archive current conversation with timestamp"""
        if not self.session_file.exists():
            return

        history = self.load_history()
        if (
            not history
            or len([m for m in history if m["role"] in ["user", "assistant"]]) == 0
        ):
            # No meaningful conversation to archive
            return

        from datetime import datetime

        # Create archive directory if it doesn't exist
        ARCHIVE_DIR.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        archive_file = ARCHIVE_DIR / f"session_{timestamp}.json"

        # Copy current session to archive
        import shutil

        shutil.copy2(self.session_file, archive_file)

        msg_count = len([m for m in history if m["role"] in ["user", "assistant"]])
        print(
            f"📦 Archived previous conversation ({msg_count // 2} exchanges) → {archive_file}"
        )

    def chat_with_files(self, user_message: str, file_paths: List[Path]) -> None:
        """Chat with one or more files"""
        print(f"🔍 Processing {len(file_paths)} file(s)...", end="\r")

        # Build content array with files and text
        content = []

        # Add each file with appropriate format
        for file_path in file_paths:
            result = self.encode_file(file_path)
            if not result:
                return

            encoded_data, mime_type, is_image = result

            if is_image:
                # Images use image_url with data URI format
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{encoded_data}",
                        },
                    }
                )
            else:
                # Documents/code use file_url with raw base64
                content.append(
                    {
                        "type": "file_url",
                        "file_url": {
                            "url": encoded_data,
                        },
                        "file_name": file_path.name,
                    }
                )

        # Add the user's question
        content.append({"type": "text", "text": user_message})

        # Create message with file attachments
        messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant. Analyze the provided document(s) and answer questions about them.",
            },
            {"role": "user", "content": content},
        ]

        try:
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=messages,  # type: ignore
                temperature=0.2,
                max_tokens=2048,
            )

            assistant_message = response.choices[0].message.content

            print("\033[K", end="")  # Clear line

            # Show analyzed files
            file_names = ", ".join(f.name for f in file_paths)

            print("\n")
            render_markdown(assistant_message or "")

            # Display citations if available
            search_results = getattr(response, "search_results", None) or getattr(
                response, "citations", None
            )
            if search_results:
                citations_text = format_citations(search_results)
                if citations_text:
                    render_markdown(citations_text)

            print()
            print(f"📄 Analyzed: {file_names}")

            # Save to history (simplified for readability - no base64 data)
            history = self.load_history()
            if not history:
                history = [
                    {
                        "role": "system",
                        "content": "You are a helpful assistant. Analyze the provided document(s) and answer questions about them.",
                    }
                ]

            # Save user message with file references (not base64 data)
            user_history_msg = f"{user_message}\n\n[Attached files: {file_names}]"
            history.append({"role": "user", "content": user_history_msg})

            if assistant_message:
                history.append({"role": "assistant", "content": assistant_message})

            self.save_history(history)

        except Exception as e:
            print(f"\n❌ Error: {e}")

    def chat_simple(
        self, user_message: str, continue_conversation: bool = False
    ) -> None:
        """Simple chat without LlamaIndex"""
        if continue_conversation:
            history = self.load_history()
            if not history:
                print("⚠ No previous conversation. Starting fresh.\n")
                history = []
        else:
            # Archive existing conversation before starting fresh
            self.archive_conversation()
            history = []

        if not history:
            history.append(
                {
                    "role": "system",
                    "content": "You are a helpful assistant. Be concise and precise.",
                }
            )

        history.append({"role": "user", "content": user_message})

        try:
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=history,  # type: ignore
                temperature=0.2,
                max_tokens=1024,
            )

            assistant_message = response.choices[0].message.content
            if assistant_message:
                history.append({"role": "assistant", "content": assistant_message})

            self.save_history(history)

            print("\n")
            render_markdown(assistant_message or "")

            # Display citations if available
            search_results = getattr(response, "search_results", None) or getattr(
                response, "citations", None
            )
            if search_results:
                citations_text = format_citations(search_results)
                if citations_text:
                    render_markdown(citations_text)

            print()

            msg_count = len([m for m in history if m["role"] in ["user", "assistant"]])
            print(f"💬 Messages: {msg_count // 2}")

        except Exception as e:
            print(f"❌ Error: {e}")

    def chat_llama(
        self, user_message: str, continue_conversation: bool = False
    ) -> None:
        """Advanced chat with LlamaIndex memory management"""
        if (
            not LLAMA_INDEX_AVAILABLE
            or ChatSummaryMemoryBuffer is None
            or ChatMessage is None
        ):
            print("❌ LlamaIndex not available")
            return

        if not continue_conversation:
            # Archive existing conversation before starting fresh
            self.archive_conversation()
            self.memory = ChatSummaryMemoryBuffer.from_defaults(
                token_limit=TOKEN_LIMIT, chat_store_key="conversation"
            )

        if self.memory is None:
            print("❌ Memory not initialized")
            return

        self.memory.put(ChatMessage(role="user", content=user_message))

        messages = self.memory.get()
        messages_dict = [{"role": m.role, "content": m.content} for m in messages]

        try:
            response = self.client.chat.completions.create(
                model=MODEL,
                messages=messages_dict,  # type: ignore
                temperature=0.2,
                max_tokens=1024,
            )

            assistant_message = response.choices[0].message.content
            if assistant_message:
                self.memory.put(
                    ChatMessage(role="assistant", content=assistant_message)
                )

            all_messages = [
                {"role": m.role, "content": m.content} for m in self.memory.get_all()
            ]
            self.save_history(
                all_messages, {"token_limit": TOKEN_LIMIT, "managed": True}
            )

            print("\n")
            render_markdown(assistant_message or "")

            # Display citations if available
            search_results = getattr(response, "search_results", None) or getattr(
                response, "citations", None
            )
            if search_results:
                citations_text = format_citations(search_results)
                if citations_text:
                    render_markdown(citations_text)

            print()

            msg_count = len(
                [m for m in all_messages if m["role"] in ["user", "assistant"]]
            )
            print(f"💬 Messages: {msg_count // 2} | 🧠 Memory-managed")

        except Exception as e:
            print(f"❌ Error: {e}")

    def chat(
        self,
        user_message: str,
        continue_conversation: bool = False,
        file_paths: Optional[List[Path]] = None,
    ) -> None:
        """Route to appropriate chat method"""
        print("🔍 Processing...", end="\r")
        print("\033[K", end="")

        if file_paths:
            self.chat_with_files(user_message, file_paths)
        elif self.use_llama:
            self.chat_llama(user_message, continue_conversation)
        else:
            self.chat_simple(user_message, continue_conversation)

    def copy_last_message(self) -> None:
        """Copy last assistant message to clipboard"""
        history = self.load_history()
        if not history:
            print("❌ No conversation history found")
            return

        # Find last assistant message
        last_assistant_msg = None
        for msg in reversed(history):
            if msg.get("role") == "assistant":
                last_assistant_msg = msg.get("content", "")
                break

        if not last_assistant_msg:
            print("❌ No assistant messages found in history")
            return

        if copy_to_clipboard(last_assistant_msg):
            print("✓ Last message copied to clipboard")
        else:
            print("❌ Failed to copy to clipboard. Install xclip, xsel, or wl-copy")

    def copy_conversation(self) -> None:
        """Copy entire conversation to clipboard"""
        history = self.load_history()
        if not history:
            print("❌ No conversation history found")
            return

        formatted = format_conversation(history)
        if copy_to_clipboard(formatted):
            msg_count = len([m for m in history if m["role"] in ["user", "assistant"]])
            print(f"✓ Conversation copied to clipboard ({msg_count // 2} exchanges)")
        else:
            print("❌ Failed to copy to clipboard. Install xclip, xsel, or wl-copy")

    def edit_conversation(self) -> None:
        """Open conversation in $EDITOR"""
        history = self.load_history()
        if not history:
            print("❌ No conversation history found")
            return

        formatted = format_conversation(history)
        editor = os.getenv("EDITOR", "nano")
        print(f"📝 Opening conversation in {editor}...")

        result = open_in_editor(formatted, readonly=False)
        if result:
            print("✓ Editor closed")
        else:
            print("❌ Error opening editor")

    def print_last_message(self) -> None:
        """Print last assistant message using glow"""
        history = self.load_history()
        if not history:
            print("❌ No conversation history found")
            return

        # Find last assistant message
        last_assistant_msg = None
        for msg in reversed(history):
            if msg.get("role") == "assistant":
                last_assistant_msg = msg.get("content", "")
                break

        if not last_assistant_msg:
            print("❌ No assistant messages found in history")
            return

        print("\n")
        render_markdown(last_assistant_msg)
        print("\n")

    def print_conversation(self) -> None:
        """Print entire conversation using glow"""
        history = self.load_history()
        if not history:
            print("❌ No conversation history found")
            return

        # Format with markdown headings for better rendering
        lines = []
        for msg in history:
            role = msg.get("role", "")
            content = msg.get("content", "")

            # Skip system messages in output
            if role == "system":
                continue

            # Format user and assistant messages with markdown
            if role == "user":
                lines.append(f"## 👤 User\n\n{content}")
            elif role == "assistant":
                lines.append(f"## 🤖 Assistant\n\n{content}")

            lines.append("\n---\n")  # Separator between messages

        formatted = "\n".join(lines).strip()

        msg_count = len([m for m in history if m["role"] in ["user", "assistant"]])
        print(f"\n💬 Conversation History ({msg_count // 2} exchanges):\n")
        render_markdown(formatted)
        print("\n")


def parse_arguments():
    """Parse command line arguments with flexible file support"""
    parser = argparse.ArgumentParser(
        description="Perplexity CLI with context management and file support",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Normal conversation
  %(prog)s "What is quantum computing?"
  %(prog)s -c "Tell me more"

  # Analyze files (last argument is the question in quotes)
  %(prog)s paper.pdf "Summarize this paper"
  %(prog)s script.py "Explain this code"
  %(prog)s screenshot.png "What's in this image?"

  # Multiple files (any file type)
  %(prog)s main.py utils.py "How do these modules work together?"
  %(prog)s diagram.png code.rs "How does this relate to the code?"

  # Clipboard and editor features
  %(prog)s -y                             # Copy last response
  %(prog)s -Y                             # Copy entire conversation
  %(prog)s -E                             # View conversation in $EDITOR
  %(prog)s -e                             # Write query in $EDITOR
  %(prog)s -e -c                          # Edit query + continue conversation
  %(prog)s file.pdf -e                    # Write query in $EDITOR about file

  # Print with glow (pretty markdown rendering)
  %(prog)s -p                             # Print last response
  %(prog)s -P                             # Print entire conversation

  # Clear history
  %(prog)s --clear

Supported: PDF, DOC, DOCX, TXT, RTF, images (PNG, JPEG, GIF, WEBP),
           code files (.py, .js, .rs, etc.), CSV, JSON, MD (max 50MB each)
        """,
    )

    parser.add_argument(
        "args",
        nargs="*",
        help="Files and question (question should be last, in quotes)",
    )
    parser.add_argument(
        "-c",
        "--continue",
        dest="continue_conv",
        action="store_true",
        help="Continue previous conversation",
    )
    parser.add_argument(
        "--clear", action="store_true", help="Clear conversation history"
    )
    parser.add_argument(
        "--llama", action="store_true", help="Use LlamaIndex memory management"
    )
    parser.add_argument(
        "-s",
        "--session-file",
        default=SESSION_FILE,
        type=Path,
        help="Session file location",
    )
    parser.add_argument(
        "-y",
        "--copy-last",
        action="store_true",
        help="Copy last assistant message to clipboard",
    )
    parser.add_argument(
        "-Y",
        "--copy-all",
        action="store_true",
        help="Copy entire conversation to clipboard",
    )
    parser.add_argument(
        "-E",
        "--edit-conversation",
        action="store_true",
        help="Open conversation in $EDITOR",
    )
    parser.add_argument(
        "-e",
        "--edit-query",
        action="store_true",
        help="Write query in $EDITOR instead of command line",
    )
    parser.add_argument(
        "-p",
        "--print-last",
        action="store_true",
        help="Print last assistant message with glow",
    )
    parser.add_argument(
        "-P",
        "--print-all",
        action="store_true",
        help="Print entire conversation with glow",
    )

    return parser


def main() -> None:
    parser = parse_arguments()
    args = parser.parse_args()

    manager = ConversationManager(args.session_file, use_llama=args.llama)

    # Handle utility commands first
    if args.clear:
        manager.clear_history()
        return

    if args.copy_last:
        manager.copy_last_message()
        return

    if args.copy_all:
        manager.copy_conversation()
        return

    if args.edit_conversation:
        manager.edit_conversation()
        return

    if args.print_last:
        manager.print_last_message()
        return

    if args.print_all:
        manager.print_conversation()
        return

    # Parse files from arguments (works with or without --edit-query)
    files: List[Path] = []
    question: Optional[str] = None

    for arg in args.args:
        path = Path(arg)
        # Check if it's a file that exists
        if path.exists() and path.is_file():
            files.append(path)
        else:
            # Assume it's the question (should be last)
            question = arg

    # Determine question source: editor or command line
    if args.edit_query:
        # Get query from editor (works with or without files)
        editor = os.getenv("EDITOR", "nano")
        if files:
            file_names = ", ".join(f.name for f in files)
            print(f"📝 Opening {editor} to write query about: {file_names}")
        else:
            print(f"📝 Opening {editor} to write your query...")

        query = open_in_editor("# Write your query below\n\n")
        if not query or query.strip().startswith("#"):
            print("❌ No query provided")
            return
        # Remove comment lines
        query = "\n".join(
            line for line in query.split("\n") if not line.strip().startswith("#")
        ).strip()
        if not query:
            print("❌ No query provided")
            return

        question = query

    # Validate we have a question
    if not question:
        if not args.args:
            parser.print_help()
        else:
            print(
                "❌ Error: Please provide a question (last argument, in quotes if multiple words)"
            )
            parser.print_help()
        return

    # Route to appropriate handler
    if files:
        manager.chat(question, file_paths=files)
    else:
        manager.chat(question, continue_conversation=args.continue_conv)


if __name__ == "__main__":
    main()
