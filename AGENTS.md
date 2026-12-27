# Instructions for AI agents

How the code is laid out, how to run the tests and how the integration and the session helper talk to each other is in [dev/README.md](dev/README.md).

## Release notes in Spanish, then in English

The release notes are what users read on the release page and in Home Assistant's update notice, and most of them read Spanish. Write every release's notes in Spanish first, then a `---` line, then the same notes in English. Both halves say the same; neither is a summary of the other. The same goes for pre-releases and for the text in `.github/maintenance-release.sh`.

## No personal data in the repository

The portal's downloads (the hourly CSV, the meter page, the list of bills) carry the account holder's name, DNI/NIE, address, contract, supply, meter and invoice numbers, and real readings, amounts and billing dates. None of it may end up in the repository: not in code, tests, fixtures, docs, commit messages or the history.

- Use made-up values in tests and examples: contract `999000001`, meter `Y20HK123456`, address `C/ Ejemplo`, and dates, amounts and readings of your own making, not copied from a real download or bill.
- Keep real downloads outside the repository, and never commit them.
- Before committing, check the diff for anything taken from a real download. A real value that has been committed has to be removed from the history too, before it is pushed.

The maintainer's email and GitHub handle may appear (commit authors, links to the repository).
