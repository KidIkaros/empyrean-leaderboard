# winning recipes

The conversion recipes behind board entries, so a measurement is reproducible
end-to-end: same checkpoint, same recipe, same engine, same serving config
(the serving half lives in the report's `config`).

- `disciplined-gguf-mtp.recipe` — qwen4-35b-a3b-disciplined-i4r (**155.8 tok/s**,
  gfx1200). Two-stage GGUF-source conversion: transforming shard merge, trunk
  conversion, then the blk.40/nextn MTP draft head appended `--reuse --in-place`.
  The merge tools and the full conversion truths live in the empyrean repo
  (`engine/tools/qwen4exp_gguf_*.py`, `engine/AGENTS.md`); the recipe header
  here documents the exact invocations. Drafting is what doubles the decode.
