# Release procedure

1. Confirm the version in main.py, pyproject.toml, version.txt, both browser manifests, and the changelog.
2. Verify the regression suite and packaged executable on Windows. Test installer, upgrade and uninstall with an isolated library. Include a clean Windows image where possible.
3. Run source, full-history and package disclosure checks. Inspect captures and retain synthetic entries only. Recheck runtime notices, corresponding source and replacement instructions.
4. Build from a clean commit. Save the build manifest, hashes, SBOM and checksummed artifacts. Present the planned publication for explicit approval.
5. Tag the matching commit and create a draft GitHub Release. Attach the reviewed assets, then publish. Use a prerelease when important behavior is only partially verified.
6. Check public asset downloads, hashes and docs from an independent session. Record results and retain earlier releases for rollback.

Release CI produces artifacts for review when dispatched. The repository owner controls publication.
