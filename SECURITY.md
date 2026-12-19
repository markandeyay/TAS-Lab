# Security

## Reporting

Please report vulnerabilities privately through GitHub's
[security advisory form](https://github.com/markandeyay/TAS-Lab/security/advisories/new),
not in a public issue. Include the version, a description, and steps to reproduce.

## Scope

TAS Lab is a local command-line tool and library. Relevant to its security:

- The `--plugin` option and the registries import and run Python code supplied by the user.
  That is intended. Loading an untrusted plugin is equivalent to running an untrusted
  program.
- The engine opens no network connections and starts no services.
- It writes only to the output directory named on the command line and to the file named by
  `bench --json`. It reads those and the movie file passed to `replay`.
- Movie files and evidence records are parsed as untrusted input. A crafted file that makes
  the parser or the verifier crash, hang, or report `verified` for a false claim is a bug
  worth reporting.

Only the latest release is supported.
