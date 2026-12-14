# Bundled report typography

The report embeds Google Sans for body text, Montserrat for section headings, and Raleway for subtitles. Regular, bold, italic, and bold-italic TrueType faces are included for all three families.

The files were downloaded from the official Google Fonts stylesheet selected by the user. `manifest.json` records the exact source URL and SHA-256 of each font; `licenses.json` preserves copyright and licensing metadata extracted from each original font. The original font files were not modified.

Compile the report with XeLaTeX. Fonts are loaded by relative path, so no system font installation or runtime network access is required. Mathematical symbols and monospaced identifiers retain TeX's specialized fonts.
