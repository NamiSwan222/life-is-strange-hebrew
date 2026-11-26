# Life is Strange (original, Steam 319630): first look (2026-11-26)
- UE3 (32-bit `Binaries/Win32/LifeIsStrange.exe`), package version 893/licensee 21. Exe has "LANGUAGE=" (UTF-16):
  `-LANGUAGE=HEB` should make UE3 read `Localization/HEB/*.HEB` (+ Engine/Localization/HEB) -> a pure `args`
  pack that only adds files. To verify in game.
- Text: `LifeIsStrangeGame/Localization/INT/*.INT` (UTF-16 ini). 91 files, 16,735 strings, ~205k words
  ([Cues] subtitles 10.5k, [Dial], [SMS], [Diary], [Journal], [SP], [Objectives], menus: Menus.INT, Sensen.INT,
  HUD.INT, GFxUI.int, TRC.INT, Pc.INT).
- Fonts: Scaleform. GFxUI.int: `[FontLib] FontLib=SN_Font_EN.fonts_en / SN_Font_JPN.fonts_jpn`;
  `[Fonts] NormalFont=Dudu Calligraphy, ItalicFont=HelvetiHandItalic, DialogueFont=HelvetiHand, RobotoFont=Roboto`
  (+ *JPN variants). Font packages `CookedPCConsoleFinal/SN_Font_EN_SF.upk`, `SN_Font_JPN_SF.upk`.
  Plan: a Hebrew font lib (SWF with Hebrew glyphs embedded under the same font names) in a new package,
  referenced from GFxUI.HEB. Tools to consider: JPEXS FFDec (SWF font embedding), UE Explorer/UModel (UPK).
- RTL: Scaleform has no bidi -> visual order + our own line wrapping (subtitle widths to measure).
- The font movie: SN_Font_EN_SF.upk is only a 542-byte reference; the SwfMovie `fonts_en` (Scaleform GFX/CFX
  data) is inside `CookedPCConsoleFinal/ExampleGame.upk` (15.7 MB, package itself uncompressed; GFX sig at
  6267029, CFX at 2883207). Plan: extract the movie, add Hebrew glyphs to the fonts (JPEXS FFDec can edit GFX),
  append the new movie data to a copy of ExampleGame.upk and repoint that export's SerialOffset/Size in the
  export table (nothing else moves). Activation: proxy redirecting ExampleGame.upk and Localization/INT/*.INT
  to tirgumim\he copies (simpler than -LANGUAGE=HEB, which UE3 may validate against a known-language list).

# 2026-11-26: fatal error on start with -tirgumim-he (fixed)
- GFxUI.int [FontLib] has two `FontLib=` lines (SN_Font_EN.fonts_en, SN_Font_JPN.fonts_jpn) but one string id, so
  build.py wrote fonts_jpn to both: fonts_en (the library with our Hebrew glyphs) was never loaded -> boxes, and a
  fatal error later. build.py now leaves kept ids and repeated keys byte-exact (GFxUI.int is no longer patched).
- With fonts_en loaded, the Hebrew glyphs crashed Scaleform on the first Hebrew screen (fatal error ~20 s in,
  deep recursive stack): gfxfont.py's Edge_C13 writer masked ax bits 10-12 with `& 3`, dropping the sign bit, so
  every negative curve x jumped by +4096 (streaks, then the crash). Fixed to `& 7`.
- Test without disturbing other windows: `steam -applaunch 319630 -tirgumim-he -windowed -ResX=1280 -ResY=720`,
  capture the 'Life Is Strange' window with PrintWindow. The game only renders while it is the foreground window.
  The game draws its own cursor: SetCursorPos clicks do not reach menu items (any-key on the title works).

# 2026-11-26: runtime arguments and font metrics
- Format strings use `#1`, `#2` (EPISODEFORMAT "Episode #1:&nbsp;#2", PAGENUMBER, ReceivedSMS...). rtl.py now treats
  them as atomic right-to-left units ("#1/#2" stays one LTR token), so the substituted line reads correctly.
- Menus.INT [Main] Date ("Date:") is drawn directly before the save date with no space; with no bidi the label
  always ends up on the far left. Its Hebrew is a single space (keep.json "blank"): the slot shows only the date.
  A literal \n in that label is ignored (single-line field). Completion: has the same shape; not seen on screen yet.
- Dudu Calligraphy's Hebrew (Amatic SC, condensed) is 1.08x taller and 1.45x wider (build.py FONT_TUNE).
- Escape (keybd_event) does not leave the save-slot screen in a windowed test run.
