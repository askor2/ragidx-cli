# ragidx-cli

A small keyword index for a folder of notes. It walks the directory, tokenizes
each markdown or text file, and stores term frequencies in a single sqlite file
so you can run top-k lookups later without loading everything into memory.

This is a learning project: the code sticks to the Python standard library and
tries to stay readable rather than clever.

## What it does

- `build` walks a notes directory and indexes `.md`, `.markdown`, `.rst`, and `.txt` files
- files above 512 KB are skipped instead of blowing up memory
- each document is hashed, so a second build only rewrites files that changed
- notes removed from disk are dropped from the index on the next build
- stopwords and one-letter tokens are ignored, so queries stay focused
- ranking uses term frequency with an inverse document frequency weight

## Usage

python -m ragidx build notes/ --db idx.db
python -m ragidx search "rpc endpoint" --db idx.db -k 3
python -m ragidx stats --db idx.db

Sample search output:

1. RPC endpoints (rpc-notes.md) score=1.847
   public rpc endpoint lists for local dev ...

## Edge cases worth knowing

- a query made only of stopwords returns nothing and exits with status 1
- a missing notes directory exits with status 2
- `--rebuild` wipes the index before the walk
- the index stores note bodies, so the sqlite file is roughly the size of your notes
- no stemming: `endpoint` and `endpoints` are different terms

## Tests

python -m unittest discover -s tests
