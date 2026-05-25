# Contributing to Hermes HR Manager

Thank you for your interest in contributing to Hermes HR Manager!

This document provides guidelines and instructions for contributing to this project.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Reporting Issues](#reporting-issues)
- [Submitting Pull Requests](#submitting-pull-requests)
- [Code Style](#code-style)
- [Testing](#testing)
- [Commit Message Conventions](#commit-message-conventions)

## Code of Conduct

This project adheres to the [Contributor Covenant Code of Conduct v2.1](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code. Please report unacceptable behavior to the project maintainers.

## Getting Started

1. **Fork the repository** on GitHub.
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/hermes-hr-manager.git
   cd hermes-hr-manager
   ```
3. **Create a virtual environment** and install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/macOS
   # or: venv\Scripts\activate  # Windows
   pip install -e ".[dev]"
   ```
4. **Install pre-commit hooks**:
   ```bash
   pip install pre-commit
   pre-commit install
   ```

## Reporting Issues

When reporting issues, please include:

- **A clear, descriptive title** summarizing the problem.
- **Steps to reproduce** the issue.
- **Expected vs. actual behavior**.
- **Python version** and **OS** information.
- **Relevant logs or error messages** (paste the full traceback).
- **Code snippets** that demonstrate the issue (if applicable).

**Please search existing issues before opening a new one** to avoid duplicates.

## Submitting Pull Requests

1. **Create a feature branch** from `main`:
   ```bash
   git checkout -b feature/your-feature-name
   # or
   git checkout -b fix/your-bug-fix-name
   ```

2. **Make your changes** following the code style and testing guidelines below.

3. **Write or update tests** as needed. All new functionality should have tests.

4. **Ensure all tests pass**:
   ```bash
   pytest
   ```

5. **Commit your changes** following the commit message conventions.

6. **Push to your fork**:
   ```bash
   git push origin feature/your-feature-name
   ```

7. **Open a Pull Request** on GitHub against the `main` branch.

   Include a clear description of your changes and link to any related issues.

## Code Style

- **Python 3.10+** is required.
- Follow **PEP 8** with a maximum line length of **100 characters**.
- Use **type hints** for all function signatures.
- Docstrings should follow **Google style**:
  ```python
  def function_name(param: str, param2: int) -> bool:
      """Short description.

      Longer description if needed.

      Args:
          param: Description of the first parameter.
          param2: Description of the second parameter.

      Returns:
          Description of the return value.
      """
  ```
- Use 4 spaces for indentation (no tabs).
- Sort imports with `isort`:
  ```bash
  isort .
  ```
- Format code with `black`:
  ```bash
  black .
  ```

## Testing

- Write tests using **pytest**.
- Aim for **>80% code coverage** on new code.
- Run tests with:
  ```bash
  pytest --cov=src --cov-report=term-missing
  ```
- Test file naming: `test_<module_name>.py` alongside the module being tested.
- Use fixtures from `conftest.py` for shared setup.

## Commit Message Conventions

We follow the [Conventional Commits](https://www.conventionalcommits.org/) specification:

```
<type>(<scope>): <subject>

[optional body]

[optional footer(s)]
```

### Types

- `feat`: A new feature.
- `fix`: A bug fix.
- `docs`: Documentation only changes.
- `style`: Changes that do not affect code meaning (formatting, etc.).
- `refactor`: A code change that neither fixes a bug nor adds a feature.
- `perf`: A code change that improves performance.
- `test`: Adding or correcting tests.
- `chore`: Changes to the build process or auxiliary tools.

### Scope

Optional. Use the affected module or component name (e.g., `feat(profile)`, `fix(constraints)`).

### Subject

- Use imperative mood: "add feature" not "added feature".
- Do not capitalize the first letter.
- No trailing period.
- Keep under 72 characters.

### Examples

```
feat(profile): add batch update support
fix(constraints): resolve memory-vault lock race condition
docs(readme): update installation instructions
```

## Questions?

Feel free to open a discussion on GitHub or contact the maintainers. Thank you for contributing!
