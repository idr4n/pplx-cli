# pplx-cli

A feature-rich command-line interface for Perplexity AI with conversation context management, file analysis support, and advanced memory management.

## Features

- 💬 **Conversational Context**: Continue multi-turn conversations with automatic history management
- 📄 **File Analysis**: Analyze PDFs, images, code files, and documents
- 🧠 **Smart Memory**: Optional LlamaIndex integration for intelligent context summarization
- 📋 **Clipboard Integration**: Copy responses and conversations to clipboard
- ✏️ **Editor Support**: Write queries and view conversations in your `$EDITOR`
- 🎨 **Pretty Output**: Markdown rendering with [glow](https://github.com/charmbracelet/glow)
- 📚 **Citation Sources**: Display search results and sources used in responses
- 💾 **Session Archive**: Automatically archive conversation history

## Installation

### Prerequisites

- Python 3.8 or higher
- A Perplexity API key (get one from [https://www.perplexity.ai/settings/api](https://www.perplexity.ai/settings/api))

### 1. Clone the repository

```bash
git clone <repository-url>
cd pplx-cli
```

### 2. Create and activate virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate  # On Linux/macOS
# or
.venv\Scripts\activate     # On Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up API key

Add your Perplexity API key to your shell configuration:

```bash
# Add to ~/.bashrc, ~/.zshrc, or equivalent
export PERPLEXITY_API_KEY="your-api-key-here"
```

Then reload your shell:

```bash
source ~/.bashrc  # or ~/.zshrc
```

### 5. Make the wrapper executable

```bash
chmod +x pplx
```

### 6. Create a symlink (Optional)

To use `pplx` from anywhere, create a symlink in your PATH:

```bash
# Option 1: Symlink to ~/.local/bin (recommended)
mkdir -p ~/.local/bin
ln -s "$(pwd)/pplx" ~/.local/bin/pplx

# Option 2: Symlink to /usr/local/bin (requires sudo)
sudo ln -s "$(pwd)/pplx" /usr/local/bin/pplx
```

Make sure `~/.local/bin` is in your PATH:

```bash
# Add to ~/.bashrc or ~/.zshrc if not already present
export PATH="$HOME/.local/bin:$PATH"
```

## Usage

### Basic Queries

```bash
# Start a new conversation
pplx "What is quantum computing?"

# Continue the conversation
pplx -c "Can you explain superposition?"

# Clear conversation history
pplx --clear
```

### File Analysis

```bash
# Analyze a PDF
pplx paper.pdf "Summarize this paper"

# Analyze code
pplx script.py "Explain what this code does"

# Analyze images
pplx screenshot.png "What's in this image?"

# Multiple files
pplx main.py utils.py "How do these modules work together?"
pplx diagram.png code.rs "How does this diagram relate to the code?"
```

**Supported file types**: PDF, DOC, DOCX, TXT, RTF, images (PNG, JPEG, GIF, WEBP), code files (`.py`, `.js`, `.rs`, etc.), CSV, JSON, Markdown (max 50MB each)

### Editor Integration

```bash
# Write query in $EDITOR
pplx -e

# Write query about a file in $EDITOR
pplx document.pdf -e

# Continue conversation with editor
pplx -e -c

# View conversation in $EDITOR
pplx -E
```

### Clipboard Operations

```bash
# Copy last response to clipboard
pplx -y

# Copy entire conversation to clipboard
pplx -Y
```

Requires one of: `xclip`, `xsel`, or `wl-copy` (Wayland)

### Pretty Printing

```bash
# Print last response (with glow if available)
pplx -p

# Print entire conversation
pplx -P
```

Install [glow](https://github.com/charmbracelet/glow) for better markdown rendering:

```bash
# On macOS
brew install glow

# On Linux
# See: https://github.com/charmbracelet/glow#installation
```

### Advanced Memory Management

Use LlamaIndex for intelligent context summarization (keeps conversations within token limits):

```bash
pplx --llama "Your question"
pplx --llama -c "Follow-up question"
```

## Command-Line Options

```
positional arguments:
  args                  Files and question (question should be last, in quotes)

options:
  -h, --help            Show this help message and exit
  -c, --continue        Continue previous conversation
  --clear               Clear conversation history
  --llama               Use LlamaIndex memory management
  -s SESSION_FILE       Custom session file location
  -y, --copy-last       Copy last assistant message to clipboard
  -Y, --copy-all        Copy entire conversation to clipboard
  -E, --edit-conversation
                        Open conversation in $EDITOR
  -e, --edit-query      Write query in $EDITOR instead of command line
  -p, --print-last      Print last assistant message with glow
  -P, --print-all       Print entire conversation with glow
```

## Configuration

### Session Files

Conversations are stored in `~/.pplx_session.json` by default. You can specify a custom location:

```bash
pplx -s /path/to/custom_session.json "Your question"
```

### Archive

Previous conversations are automatically archived to `~/.pplx_archive/` when starting a new conversation (without `-c`).

### Models

The CLI uses the `sonar-pro` model by default. You can modify the `MODEL` variable in `pplx.py` to use different models.

## Examples

### Research workflow

```bash
# Start research
pplx "What are the latest developments in quantum computing?"

# Deep dive
pplx -c "What companies are leading in this field?"

# Save the conversation
pplx -Y  # Copy to clipboard

# View full conversation
pplx -P
```

### Code review

```bash
# Analyze code
pplx script.py "Review this code for bugs and improvements"

# Ask follow-up in editor
pplx -e -c
```

### Document analysis

```bash
# Compare documents
pplx report1.pdf report2.pdf "What are the key differences?"

# Extract information
pplx contract.pdf "What are the payment terms?"
```

## Troubleshooting

### Command not found after symlinking

Ensure the directory is in your PATH:

```bash
echo $PATH | grep -q "$HOME/.local/bin" && echo "Found" || echo "Not found"
```

If not found, add to your shell config:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

### Clipboard not working

Install a clipboard tool:

```bash
# Wayland
sudo apt install wl-clipboard

# X11
sudo apt install xclip
# or
sudo apt install xsel
```

### API Key errors

Verify your API key is set:

```bash
echo $PERPLEXITY_API_KEY
```

If empty, add to your shell config and reload.

## License

MIT License - See LICENSE file for details.

## Contributing

Feel free to open issues or submit pull requests for improvements.
