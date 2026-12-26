# Contributing

- Report faults with the bug form; paste the log from step 4.
- `airgap.py` holds the tables and installer templates. After changing one, run `python3 tools/build_web.py`.
- If you change how something is scanned or chosen, change `airgap.py` **and** `docs/airgap.js`, then run
  `python3 -m unittest discover -s tests` (needs Node 18+ and PyPI for all of it).
- Keep it light: standard library only in Python, no libraries in the page, and it must run on a 7th-gen Core i3.

Contributions fall under the same licence as the project (PolyForm Noncommercial 1.0.0).
