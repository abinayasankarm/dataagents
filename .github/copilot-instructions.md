# Code Generation Rules

## 1. Avoid Generating Markdown Files for Major Edits
* When asked to make major edits or architectural changes to the codebase, modify the existing source code files directly.
* Do not create new `.md` files to explain, document, or outline the code changes unless explicitly requested by the user.

## 2. Eliminate Repetitive Comment Dividers
* Do not wrap code snippets, blocks, or edits with repetitive comment lines.
* Strictly avoid placing divider lines like `#---`, `//---`, or `#===` above and below the generated code blocks.
* Keep comments minimal, functional, and clean.
