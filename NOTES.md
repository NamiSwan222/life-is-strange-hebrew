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
