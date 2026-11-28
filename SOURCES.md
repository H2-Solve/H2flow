# Textbook sources

The books come from OpenStax's official content repositories on GitHub. The repositories are **not** stored in
this repo; clone them next to it, outside the project folder. Always clone shallowly (`--depth 1`) and note the
commit, so an index can be rebuilt from the same version of the books.

| Bundle | Books it contains | Commit used |
| --- | --- | --- |
| `openstax/osbooks-calculus-bundle` | Calculus Volumes 1, 2, 3 | `8dbc2ce19e804924b2517b89ac72ee45be949d15` |
| `openstax/osbooks-college-algebra-bundle` | College Algebra 2e, Precalculus 2e, Algebra and Trigonometry 2e, College Algebra with Corequisite Support 2e | `6bf6de6f5eecb1abb757c6a14223346b3cbf81e2` |
| `openstax/osbooks-prealgebra-bundle` | Prealgebra 2e, Elementary Algebra 2e, Intermediate Algebra 2e, and a fourth book with slug `healthcare-foundations` (left out of our index) | `efab2179afac4df11c6bbd5a9392391937836d06` |
| `openstax/osbooks-introductory-statistics-bundle` | Introductory Statistics 2e, Introductory Business Statistics 2e | `24e9884724b13baba2b8879d03103cccafc7e25d` |

Clone:

```
git clone --depth 1 https://github.com/openstax/osbooks-college-algebra-bundle.git
git -C osbooks-college-algebra-bundle rev-parse HEAD
```

## Check a bundle before loading it

```
python -m search.audit --bundle <path-to-bundle>
python -m search.audit --bundle <path-to-bundle> --samples 2   # real examples of each problem
python -m search.index --bundle <path-to-bundle> --list-books
python -m search.index --bundle <path-to-bundle> --book <slug> --outline
```

## Rebuild the whole index from scratch

`--reset` deletes the index, so use it only on the first command. Each later command adds to it.

```
python -m search.index --bundle <calculus-bundle> --reset
python -m search.index --bundle <college-algebra-bundle>
python -m search.index --bundle <prealgebra-bundle> --exclude healthcare-foundations
python -m search.index --bundle <introductory-statistics-bundle>
python -m search.evaluate --baseline eval/baseline.json   # did adding books crowd out calculus answers?
```

- `--book <slug>` loads one book of a bundle; `--exclude a,b` loads every book except those.
- Chunk IDs are `<module_id>:<n>`, so re-running a load replaces chunks instead of duplicating them.
  If you change the parser or chunker, rebuild with `--reset`.

## Books that share chapters

College Algebra 2e shares 68 of its 69 modules with Algebra and Trigonometry 2e (the Corequisite Support book
does too), and Precalculus 2e shares 45 of its 87. Each chunk therefore has:

- `books`: every book in the bundle that contains the passage, e.g. `["algebra-and-trigonometry-2e",
  "college-algebra-2e", "college-algebra-corequisite-support-2e"]`. It does not depend on what you load.
- `book_id`: the book you selected with `--book`, or otherwise the first loaded book that contains it.

To search one book, filter on `books`: `get_documents(query, book="college-algebra-2e")` or
`python -m search.retrieve "..." --book college-algebra-2e`.

## Symbols in search

The text analyzer indexes math symbols as the words people search with (stored text is unchanged), e.g.
the sum sign as "sum summation sigma", pi as "pi", `%` as "percent", the integral sign as "integral". The full
list is `SYMBOL_WORDS` in `search/index.py`.

## Audit results (after the parser handles tables, brackets, limits, sums, accents, inline sup/sub)

| Bundle | Unique modules | Parse failures | Chunks | Tables | Media elements |
| --- | --- | --- | --- | --- | --- |
| college algebra | 138 | 0 | 5,505 | 721 in 107 modules (90,790 characters) | 2,870 |
| prealgebra | 270 | 0 | 7,622 | 3,125 in 221 modules (618,346 characters) | 11,271 |
| statistics | 179 | 0 | 4,170 | 810 in 117 modules (138,169 characters) | 762 |

- Modules with no chunks: 0 (college algebra), 4 chapter introductions (prealgebra), 0 (statistics).
- Not indexed: the content of images and graphs (media). Tables longer than 1,500 characters are cut and say
  how many rows were left out.

## Licence

OpenStax describes these books as Creative Commons Attribution-NonCommercial-ShareAlike (the calculus
collection file states CC BY-NC-SA 4.0). Check each repository's `LICENSE` file before using the books beyond a
hobby project, and credit OpenStax.