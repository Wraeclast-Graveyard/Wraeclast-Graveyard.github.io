# Wraeclast Graveyard

*The Death Recap tells you what killed you. The Graveyard shows you how to see it coming.*

A fan-made Path of Exile 2 companion: boss attacks searchable by what you saw, each with a short clip of the tell and the answer.

## Adding graves (the tagger)

1. Double-click **Start Tagger.bat**. A browser tab opens at `http://localhost:8765`.
2. Pick a raw clip on the left (it reads SteelSeries Moments' folder).
3. Find the attack, press **I** where the tell starts and **O** just after the hit lands.
4. Fill in the boss, name, tell and tags, then click **Bury it**. The tagger trims the clip into `clips/` and adds the entry to `data/graves.json`.
5. Click **Done with this clip** when you've got everything out of it.
6. Push the changes to GitHub, and the live site updates.

First time only: the tagger needs ffmpeg. If it says ffmpeg is missing, run `winget install Gyan.FFmpeg` in Command Prompt and restart the tagger.

Settings (raw clip folder, clip size and quality) live in `tagger/config.json`, created the first time the tagger runs.

## Layout

- `index.html`, `assets/`: the site
- `data/graves.json`: every boss and attack
- `data/lexicon.json`: the tag choices (answers, shapes, damage types, danger tiers)
- `clips/`: trimmed clips and poster images
- `tagger/`: the local tagging tool (not part of the live site)
