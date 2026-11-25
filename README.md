# Life is Strange (2015) – Hebrew (Tirgumim)

Full Hebrew translation of Life is Strange (all 5 episodes, Steam 319630): subtitles, dialogue choices, SMS,
Max's diary and journal, notes and documents, objectives, menus, settings, tutorials, achievements and credit
roles. Hebrew is active only when the game is started from the Tirgumim launcher ("שחק בעברית"); a Steam
start stays English.

## How it works
- `Binaries/Win32/XINPUT1_3.dll` (tools/proxy, 32-bit): the game loads it from its own folder. It forwards
  XInput to the system DLL, and only when the command line has `-tirgumim-he` (the launcher starts
  `steam -applaunch 319630 -tirgumim-he`) it redirects reads of the files listed in
  `Binaries/Win32/tirgumim/he/redirect.cfg` to the Hebrew copies next to it. The game folder is unchanged.
- Hebrew copies (made by the launcher from the player's own files with binary patches):
  - `Localization/INT/*.INT`: same keys, Hebrew in left-to-right visual order (Scaleform has no bidi).
  - `CookedPCConsoleFinal/ExampleGame.upk`: the Scaleform font library `fonts_en` with Hebrew letters
    added to its four fonts (Dudu Calligraphy ← Amatic SC Bold, HelvetiHand/Italic ← Playpen Sans Hebrew,
    Roboto ← Rubik; all OFL). The package stays LZO-compressed: chunk 0 and the new movie are appended.
  - `PCConsoleFINALTOC.txt`: the engine's file-size table with the new sizes.

## Tools (`tools/`)
| file | what |
|---|---|
| extract.py | INT files → `work/en/strings.json` (id = `file|section|key`) |
| merge.py, unify.py | merge translated batches; one form for recurring terms |
| coverage.py | 100% check: `|` chunks, `\n`, `<IMG`, `&nbsp;`, `&#91;`/`&#93;`, `[CODES]`, Hebrew letters; `translation/keep.json` = strings that stay as in English (technical GFxUI entries, band names, passwords, legal text) |
| lzo.py, upk.py | UE3 package: LZO1X decompression, names/imports/exports |
| swf.py, gfxfont.py | GFX tags; Scaleform `DefineCompactedFont` reader and glyph adder (format from JPEXS FFDec) |
| rtl.py | logical → visual Hebrew, game codes kept atomic |
| build.py | builds `work/pack` and `work/build`, writes the patch list in `pack/pack.config.json` |
| proxy/ | the XINPUT1_3.dll proxy (`build.cmd`) |
| make-pack.cmd | launcher `make-pack` → `work/out/life-is-strange-he-<ver>.zip` |

Downloaded to `tools/bin/fonts` (not committed): Amatic SC Bold and Playpen Sans Hebrew from
github.com/google/fonts (OFL), Rubik (OFL, copied from our It Takes Two tools). Python: fontTools.

## Build
```
python tools/extract.py
python tools/coverage.py
tools\proxy\build.cmd
python tools/build.py
tools\make-pack.cmd 1.0.0
```

Translation: `translation/he/strings.json`; terms and style: `glossary.md`.
