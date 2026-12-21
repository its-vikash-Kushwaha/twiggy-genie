# Day 1: dataset foundation

Python 3.10 or newer is required. From the repository root:

    python backend/import_dataset.py
    python -m unittest discover -s tests -v

The import defaults to twiggy_genie_v1 and writes twiggy.db. Pass --source or --database to change the paths. Re-import replaces catalogue rows transactionally; it is intended for development and must not be used to replace production data without a migration plan.

The initial schema stores restaurants and dishes with their original IDs, searchable columns, source JSON, and a foreign key. The test checks both dataset counts, the D0001 relationship, foreign-key consistency, and repeat imports.

The React and FastAPI prototypes remain in frontend and backend respectively. The old root Node prototype is preserved for now and is not the chosen architecture. The existing root README describes that older prototype; this document is the authoritative status for Day 1.
