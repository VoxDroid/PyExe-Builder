# Security Policy

## Supported Versions

Security updates are provided for the following versions of PyExe-Builder:

| Version | Supported |
| ------- | --------- |
| 2.0.x   | Yes       |
| < 2.0   | No        |

## Reporting a Vulnerability

If you discover a security vulnerability in PyExe-Builder, please report it responsibly through GitHub Security Advisories at https://github.com/VoxDroid/PyExe-Builder/security/advisories/new or contact the maintainer directly.

Please include:
- A clear description of the vulnerability and affected component
- Minimal reproduction steps or proof-of-concept
- Potential impact and any suggested remediation

You can expect an initial acknowledgement within 48 hours and regular status updates until a fix is released.

## Security Best Practices

- Keep dependencies up to date using `pip install --upgrade -e .`
- Use Python 3.11 or newer
- Review `requirements.txt` entries before approving automatic dependency installation
- Verify SHA-256 checksums for downloaded release binaries
