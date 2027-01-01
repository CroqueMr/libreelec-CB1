![LibreELEC × CB1](images/r31/ink.svg)

# R3.1.0 · Changes since R3.0.0

[Watch the extended tour · 2:17 · 1080p](https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/7a9dcb82dfe2151029eeb1050bd2dfc0be0bbb5b/docs/cb1/images/r31/tour.mp4) · [Component versions](VERSIONS.md)

![1917 on Home in Ink](images/r31/home.webp)

## Keep watching on Home

<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/7a9dcb82dfe2151029eeb1050bd2dfc0be0bbb5b/docs/cb1/images/r31/now-playing.gif" width="768" alt="1917 keeps playing in the Now playing pill on Home. Press Up and choose Stop to close it.">
</p>

With background playback enabled, leave full screen and the film keeps playing in the **Now playing** pill. Select the pill to return to the film, or press **Up** to pause or stop. When you stop, the tabs slide back to the centre.

Video pauses by default. To keep it playing, turn on **Configure skin → Advanced features → Continue playback in background**. This can increase the load on slower devices.

## Film details

Film details keep the poster, resume actions, audio, subtitles and cast on one screen.

<p>
  <a href="images/r31/movies.webp"><img src="images/r31/movies.webp" width="49%" alt="Movies"></a>
  <a href="images/r31/film.webp"><img src="images/r31/film.webp" width="49%" alt="1917 with its cast"></a>
</p>

## Configure skin

Start on Home, Movies, TV shows or Favourites. Hide Home if you prefer to open straight into your collection. Preview Ink, Slate, Altair, Frost and Boreal before you apply a theme. First-run setup lets you do this now or come back to it later.

<p>
  <a href="images/r31/appearance.webp"><img src="images/r31/appearance.webp" width="49%" alt="Appearance"></a>
  <a href="images/r31/palette.webp"><img src="images/r31/palette.webp" width="49%" alt="Choosing a theme"></a>
</p>
<p>
  <a href="images/r31/layout.webp"><img src="images/r31/layout.webp" width="49%" alt="Layout by tab"></a>
  <a href="images/r31/artwork.webp"><img src="images/r31/artwork.webp" width="49%" alt="Poster formats"></a>
</p>

Choose **Carousel** or **Scroller**. Both support five or six landscape tiles or seven portrait posters. Movies, TV shows and Favourites can also use a grid or a list.

<p>
  <a href="images/r31/five.webp"><img src="images/r31/five.webp" width="49%" alt="Five landscape tiles"></a>
  <a href="images/r31/home.webp"><img src="images/r31/home.webp" width="49%" alt="Six landscape tiles"></a>
</p>
<p>
  <a href="images/r31/seven.webp"><img src="images/r31/seven.webp" width="49%" alt="Seven portrait posters"></a>
  <a href="images/r31/scroller.webp"><img src="images/r31/scroller.webp" width="49%" alt="Scroller after moving down one row"></a>
</p>

Rearrange tabs and rows, add Favourites to Home and choose how long unfinished titles stay in Continue watching. The default is 12 weeks.

<p>
  <a href="images/r31/tabs.webp"><img src="images/r31/tabs.webp" width="49%" alt="Customise tabs"></a>
  <a href="images/r31/rows.webp"><img src="images/r31/rows.webp" width="49%" alt="Customise rows"></a>
</p>
![Advanced features](images/r31/advanced.webp)

## Music and Now playing

Browse albums, choose a track and see what comes next in the queue. Go back to your library and the **Now playing** pill follows you. Select it to reopen the player, or press **Up** for pause, resume and stop.

<p>
  <a href="images/r31/tracks.webp"><img src="images/r31/tracks.webp" width="49%" alt="Album and track list"></a>
  <a href="images/r31/player.webp"><img src="images/r31/player.webp" width="49%" alt="Music player with queue"></a>
</p>

<p>
  <a href="images/r31/now-playing.webp"><img src="images/r31/now-playing.webp" width="49%" alt="Now playing on Home"></a>
  <a href="images/r31/controls.webp"><img src="images/r31/controls.webp" width="49%" alt="Pause and stop on Home"></a>
</p>

## Omniphony Monitor with passthrough

Choose **Omniphony Monitor** in Quick Switch, Kodi audio settings, CB1 Studio or CB1 Remote. Kodi keeps its audio settings. With passthrough, Monitor analyses a copy after Kodi applies DialNorm. The receiver still decodes the bitstream.

The object view depends on the decoder. Speaker meters show a reference mix, not the levels measured at your receiver. [Audio paths and gain](OMNIPHONY.md#omniphony-monitor)

![Omniphony Monitor in Kodi audio settings](images/r31/monitor.webp)

![Six audio objects in the rotating CB1 Studio scene](images/r31/scene.gif)

*The Studio demo uses simulated object positions and levels to illustrate a full rotation of the scene.*

## Other changes

- Choose a theme and window outlines separately for Kodi, CB1 Studio and CB1 Remote. Internal dividers stay visible when outlines are off.
- Turn off a paired LG display or blank the screen while the player stays reachable. Full shutdown remains available.
- Improved profile switching, language changes and navigation through LibreELEC settings.
- Corrected Blu-ray Dolby Digital Plus 7.1 DialNorm handling and passthrough format labels.
- Improved subtitle and overlay handling in Dolby Vision, including TV-led playback.

For standard Kodi, [CB1 Abyss Skin 1.0.0](https://github.com/CroqueMr/CB1-Abyss-Skin/releases/tag/v1.0.1) includes the library, music player and Now playing pill. CB1 processing and Omniphony require the integrated build.

*Demo library credits · [1917 cast portraits on TMDB](https://www.themoviedb.org/movie/530915-1917/cast).*
