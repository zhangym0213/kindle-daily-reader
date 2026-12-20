# EPUB inputs and commands

Use the standard-library-only script with UTF-8 JSON. The agent first verifies the original and prepares accurate annotations; packaging is deterministic.

## Frozen source JSON

Fields: title, author, language (zh or en), source_url, scope (全文 / precise excerpt boundaries), rights (permission/license plus required credit; nonempty), and ordered blocks. Optional publication. Every visible text unit has a stable key b1, b2, etc. (one-based block order).

Example:
    {
      "title": "A Small Observation",
      "author": "Sample author",
      "language": "en",
      "source_url": "https://example.org/original",
      "scope": "Full text",
      "rights": "Original offline sample, authorized for reproduction and translation.",
      "blocks": [
        {"type": "heading", "text": "An observation"},
        {"type": "paragraph", "text": "We saw a narrow strait. The strait was calm."},
        {"type": "figure", "file": "chart.png", "alt": "A plot of the observations"},
        {"type": "caption", "text": "The observed pattern."},
        {"type": "table", "rows": [["Year", "Count"], ["1900", "2"]], "header": true}
      ]
    }

Supported types: paragraph, heading, quote, caption, list-item (preserve original explicit list marker as text when present), source-note, figure, table. Keep figure files relative to the source JSON directory; supported raster types PNG/JPEG/GIF, and self-contained non-scripted SVG. Supply meaningful alt and put the verbatim caption in a separate caption block. For a table, preserve rectangular rows, exact cells (including blanks) and whether the first row is a header. Table cell keys are e.g. b5-r1-c1 (one-based block, row, column). For complex layouts, nested lists, original linked notes, equations or inline rich styling not represented by these blocks, do not discard meaningful content: extend packaging/verification to preserve it or explain and stop before delivery. Keep text and permissions independently checked.

## Annotations JSON

For English map each nonempty visible text unit except numeric-only cells to sentence units and word notes. Each sentence unit's text must be an exact slice; concatenation must equal the original unit character-for-character. Include intersentence whitespace in the preceding slice (the note marker is placed before trailing whitespace). Include a Chinese translation for each sentence or sentence-like fragment, heading, caption, or nonnumeric table cell. Word notes have exact surface term, contextual meaning and zero-based Unicode character offset within the entire unit (not bytes). Add one note for a selected term at its first whole-word occurrence across units, case-insensitively; do not duplicate notes. Review inflections and semantic variants manually.

Example annotations (correspond to source above):
    {
      "b1": {"sentences":[{"text":"An observation","translation":"一个观察"}],"words":[]},
      "b2": {
        "sentences": [
          {"text":"We saw a narrow strait. ","translation":"我们看见了一条狭窄的海峡。"},
          {"text":"The strait was calm.","translation":"海峡风平浪静。"}
        ],
        "words":[{"term":"strait","offset":16,"meaning":"海峡；连接两片水域的狭窄水道。"}]
      },
      "b4":{"sentences":[{"text":"The observed pattern.","translation":"观察到的规律。"}],"words":[]},
      "b5-r1-c1":{"sentences":[{"text":"Year","translation":"年份"}],"words":[]},
      "b5-r1-c2":{"sentences":[{"text":"Count","translation":"数量"}],"words":[]}
    }

For Chinese omit --annotations or pass an empty JSON object. Translation/definition accuracy and real sentence granularity require editorial review; the script checks each supplied sentence slice is covered, linked at its precise end and the original text unchanged.

## Commands

    python3 scripts/epub.py build --source source.json --annotations annotations.json --output reading.epub
    python3 scripts/epub.py validate --source source.json --annotations annotations.json --epub reading.epub
    python3 scripts/test_epub.py

Builder verifies ZIP, package and content. The separate validator checks those again against the independent frozen inputs after any edits. If installed, also run epubcheck reading.epub. Do not send if any check fails. Offline testing creates no email and requires no internet.
