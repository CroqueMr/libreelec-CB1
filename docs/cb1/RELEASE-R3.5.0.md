![LibreELEC × CB1](images/r35/ink.svg)

# R3.5.0 · Changes since R3.0.0

[Watch the extended tour · 2:26 · 1080p](https://github.com/CroqueMr/libreelec-CB1/raw/refs/heads/release/r3.5.0/docs/cb1/images/r35/tour.mp4) · [Component versions](VERSIONS.md)

![1917 on Home in Ink](images/r35/home.webp)

## Films and series

Film details keep the poster, resume actions, audio, subtitles and cast on one screen. Series remember the selected season. Pick a season to see its poster, then choose an episode to see the still and synopsis. Home handles next episodes and resume points more reliably.

<p>
  <a href="images/r35/movies.webp"><img src="images/r35/movies.webp" width="49%" alt="Movies"></a>
  <a href="images/r35/film.webp"><img src="images/r35/film.webp" width="49%" alt="1917 with its cast"></a>
</p>
<p>
  <a href="images/r35/shows.webp"><img src="images/r35/shows.webp" width="49%" alt="TV shows, six across"></a>
  <a href="images/r35/series.webp"><img src="images/r35/series.webp" width="49%" alt="Severance"></a>
</p>
<p>
  <a href="images/r35/season.webp"><img src="images/r35/season.webp" width="49%" alt="Season 2 artwork"></a>
  <a href="images/r35/episode.webp"><img src="images/r35/episode.webp" width="49%" alt="Episode details"></a>
</p>

## Configure skin

Start on Home, Movies, TV shows or Favourites. Hide Home if you prefer to open straight into your collection. Preview Ink, Slate, Altair, Frost and Boreal before you apply a theme. First-run setup lets you do this now or come back to it later.

<p>
  <a href="images/r35/appearance.webp"><img src="images/r35/appearance.webp" width="49%" alt="Appearance"></a>
  <a href="images/r35/palette.webp"><img src="images/r35/palette.webp" width="49%" alt="Choosing a theme"></a>
</p>
<p>
  <a href="images/r35/layout.webp"><img src="images/r35/layout.webp" width="49%" alt="Layout by tab"></a>
  <a href="images/r35/artwork.webp"><img src="images/r35/artwork.webp" width="49%" alt="Poster formats"></a>
</p>

Choose **Carousel** or **Scroller**. Both support five or six landscape tiles or seven portrait posters. Movies, TV shows and Favourites can also use a grid or a list.

<p>
  <a href="images/r35/five.webp"><img src="images/r35/five.webp" width="49%" alt="Five landscape tiles"></a>
  <a href="images/r35/home.webp"><img src="images/r35/home.webp" width="49%" alt="Six landscape tiles"></a>
</p>
<p>
  <a href="images/r35/seven.webp"><img src="images/r35/seven.webp" width="49%" alt="Seven portrait posters"></a>
  <a href="images/r35/scroller.webp"><img src="images/r35/scroller.webp" width="49%" alt="Scroller after moving down one row"></a>
</p>

Rearrange tabs and rows, add Favourites to Home and choose how long unfinished titles stay in Continue watching. The default is 12 weeks.

<p>
  <a href="images/r35/tabs.webp"><img src="images/r35/tabs.webp" width="49%" alt="Customise tabs"></a>
  <a href="images/r35/rows.webp"><img src="images/r35/rows.webp" width="49%" alt="Customise rows"></a>
</p>
![Advanced features](images/r35/advanced.webp)

## Music and Now playing

Browse albums, choose a track and see what comes next in the queue. Go back to your library and the **Now playing** pill follows you. Select it to reopen the player, or press **Up** for pause, resume and stop.

<p>
  <a href="images/r35/tracks.webp"><img src="images/r35/tracks.webp" width="49%" alt="Album and track list"></a>
  <a href="images/r35/player.webp"><img src="images/r35/player.webp" width="49%" alt="Music player with queue"></a>
</p>

Video pauses when you leave full screen by default. To keep it playing, enable **Configure skin → Advanced features → Continue playback in background**. This can increase the load on slower devices.

<p>
  <a href="images/r35/now-playing.webp"><img src="images/r35/now-playing.webp" width="49%" alt="Now playing on Home"></a>
  <a href="images/r35/controls.webp"><img src="images/r35/controls.webp" width="49%" alt="Pause and stop on Home"></a>
</p>

## Omniphony Monitor with passthrough

Choose **Omniphony Monitor** in Quick Switch, Kodi audio settings, CB1 Studio or CB1 Remote. Kodi keeps its audio settings. With passthrough, Monitor analyses a copy after Kodi applies DialNorm. The receiver still decodes the bitstream.

The object view depends on the decoder. Speaker meters show a reference mix, not the levels measured at your receiver. [Audio paths and gain](OMNIPHONY.md#omniphony-monitor)

![Omniphony Monitor in Kodi audio settings](images/r35/monitor.webp)

![Six audio objects in the rotating CB1 Studio scene](images/r35/scene.gif)

*The Studio demo uses simulated object positions and levels to illustrate a full rotation of the scene.*

## Other changes

- Choose a theme and window outlines separately for Kodi, CB1 Studio and CB1 Remote. Internal dividers stay visible when outlines are off.
- Turn off a paired LG display or blank the screen while the player stays reachable. Full shutdown remains available.
- Improved profile switching, language changes and navigation through LibreELEC settings.
- Corrected Blu-ray Dolby Digital Plus 7.1 DialNorm handling and passthrough format labels.
- Improved subtitle and overlay handling in Dolby Vision, including TV-led playback.

For standard Kodi, [CB1 Abyss Skin 1.0.0](https://github.com/CroqueMr/CB1-Abyss-Skin/releases/tag/v1.0.0) includes the library, music player and Now playing pill. CB1 processing and Omniphony require the integrated build.

*Demo library credits · [1917 cast portraits on TMDB](https://www.themoviedb.org/movie/530915-1917/cast).*
