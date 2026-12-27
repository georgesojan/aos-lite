echo "Update About (fastfetch) branding and logos to AOS Lite"

config="$HOME/.config/fastfetch/config.jsonc"
if [[ -f $config ]] && grep -q 'Omarchy A \$version' "$config"; then
  python3 - "$config" <<'PY'
import os, sys
path = sys.argv[1]
text = open(path).read()
new = text.replace('Omarchy A $version', 'AOS Lite $version')
if new != text:
    open(path + '.new', 'w').write(new)
    os.replace(path + '.new', path)
PY
fi

for name in about.txt about-compact.txt; do
  src="/usr/share/omarchy/fastfetch/$name"
  dst="$HOME/.config/omarchy/branding/$name"
  if [[ -f $src && -d "$HOME/.config/omarchy/branding" ]]; then
    cp "$src" "$dst"
  fi
done
