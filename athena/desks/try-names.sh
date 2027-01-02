#!/bin/sh
# For athena/desks/try-inside.sh: an extension that asks this GNOME for every name that Athena's extension uses, also those that a short trial never reaches,
# and takes the keyboard for a moment as "Type on the phone" does.
# It writes what fails into ~/missing-names; an empty file is good.
set -eu
cd "$(dirname "$0")/../../shell-ext"
to="$HOME/.local/share/gnome-shell/extensions/names@try"; mkdir -p "$to"
sed 's/"uuid":"[^"]*"/"uuid":"names@try"/; s/"settings-schema":"[^"]*",//' metadata.json > "$to/metadata.json"
# left out: what the code itself asks for with "?." or a "?" before it uses it
names=$(sed -E 's,//.*,,; s/[A-Za-z_.]+\?\.//g; s/\?\? global[A-Za-z_.]+//g' extension.js start.js card.js undo.js board.js away.js keys.js | grep -vE 'Clutter\.GrabState \?' | grep -oE "\b(global|Main|Photo|Clutter|Cogl|Meta|Shell|St|Pango|PangoCairo|Graphene|GdkPixbuf)(\.[A-Za-z_][A-Za-z0-9_]*)+" | sort -u | sed "s/.*/'&',/" | tr -d '\n')
cat > "$to/extension.js" <<J
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
const from = {Main: 'resource:///org/gnome/shell/ui/main.js', Photo: 'resource:///org/gnome/shell/ui/screenshot.js'};
export default class Names extends Extension {
  async enable() {
    const main = await import(from.Main), gone = [], has = {global};
    for (const name of [$names]) {
      const [first, ...rest] = name.split('.');
      try { has[first] ??= from[first] ? await import(from[first]) : (await import('gi://' + first)).default; } catch (e) { gone.push(first + ': ' + e.message); continue; }
      let at = has[first];
      for (const part of rest) { if (at === null) break; if (at[part] === undefined) { gone.push(name); break; } at = at[part]; }
    }
    main.overview.hide(); await new Promise((ok) => GLib.timeout_add(0, 2500, () => { ok(); return false; }));
    try {
      const {Keys} = await import('file://' + GLib.get_home_dir() + '/.local/share/gnome-shell/extensions/grab-throw@local/keys.js'), keys = new Keys(() => null, () => {});
      if (!keys._take({text: 'A trial', ratio: .46})) gone.push('typing on the phone: no keyboard');
      keys.end();
    } catch (e) { gone.push('typing on the phone: ' + e.message); }
    GLib.file_set_contents(GLib.get_home_dir() + '/missing-names', [...new Set(gone)].join('\n'));
  }
  disable() {}
}
J
