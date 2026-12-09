# Contributing

Thank you for your interest. This is a small project with one maintainer, at
an early stage (see the status in [README.md](README.md)).

## Before you start

- **Issues are welcome:** bug reports, ideas and questions.
- **For a pull request, open an issue first,** so we agree on the change
  before you spend time on it.

## Product boundaries

Every change respects the boundaries in [`CLAUDE.md`](CLAUDE.md) (B1-B6). In
short:

- **Audio stays on the PC.** No cloud recognition and no telemetry. Only
  finals (final subtitle text) go to the translator.
- **Paid translation stays opt-in.** No automatic switch to a paid provider.
- **Devices are read-only.** Shared mode only; no change to any device
  setting or to Windows' default devices.
- **Facts carry a date.** A model ID, base URL, price or quota in code or docs
  carries its source and the date it was checked.
- **Licenses come first.** Record a library's or model's license before adding
  it. No AGPL code; anything that forbids redistribution is left out.
- **Scope stays focused.** Features version 1 leaves out (listed in the
  README) are discussed in their own issue.

## The specification files

`CLAUDE.md`, `AGENTS.md` and `GEMINI.md` are byte-identical, so a change must
land in all three. Changes to them, or to `.workflow-references/`, are
proposed in an issue first.

## Git conventions

- **Branches:** `feature/<short-description>`, `fix/<short-description>`,
  `docs/<short-description>`.
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/) --
  `type(scope): description`, with type one of `feat`, `fix`, `refactor`,
  `docs`, `test`, `chore`. One commit is one logical change.
- **Full rules:**
  [`.workflow-references/GIT_WORKFLOW.md`](.workflow-references/GIT_WORKFLOW.md).

## Tests

Write the check first and see it fail, then write the code (red before
green). The check ladder in
[`phase-2-execution.md`](.workflow-references/phase-2-execution.md) says what
each kind of check may claim.

## Keep private data out

This repository is public. Never commit:

- keys -- they belong in Windows Credential Manager;
- recordings of anyone's voice, or transcripts of them;
- saved session files (transcript files and audio files);
- your email address, or a local path that contains your user name.

The `.gitignore` blocks the common cases. For more protection, turn on the
privacy guard once per clone:

```sh
git config core.hooksPath scripts/hooks
```

It refuses a commit that would publish your email address or your local user
path. To keep your email out of commit history too, commit with your GitHub
noreply address (GitHub: Settings -> Emails).

## License

By contributing, you agree that your contributions are licensed under this
project's license (see [LICENSE](LICENSE)).
