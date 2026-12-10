For release binaries, use actual publisher metadata and a matching platform
bundle. `llewm update check --manifest MANIFEST --artifact BUNDLE --output json`
checks identity/size/hash, not publisher authenticity or whether it is latest.
Verify provenance and published signatures separately. If no trustworthy released
artifact exists, report that and offer the source path. Preserve package-manager
ownership instead of overwriting its files with a manual install.
