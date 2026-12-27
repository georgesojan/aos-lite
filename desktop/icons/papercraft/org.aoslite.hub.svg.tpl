<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>AOS Hub</title>
  <desc>A rounded hub tile in the theme's colors with four connected nodes around a central core and a hard shadow.</desc>
  <defs>
    <linearGradient id="main" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="{{ icon_main }}"/>
      <stop offset="1" stop-color="{{ icon_main_end }}"/>
    </linearGradient>
  </defs>
  <rect x="76" y="86" width="360" height="360" rx="88" fill="{{ icon_shadow }}"/>
  <rect x="76" y="76" width="360" height="360" rx="88" fill="url(#main)" stroke="{{ icon_edge }}" stroke-width="3"/>
  <path d="M178 178 L256 256 L334 178 M178 334 L256 256 L334 334" fill="none" stroke="{{ icon_paper }}" stroke-width="22" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="178" cy="178" r="30" fill="{{ icon_paper }}"/>
  <circle cx="334" cy="178" r="30" fill="{{ icon_paper }}"/>
  <circle cx="178" cy="334" r="30" fill="{{ icon_paper }}"/>
  <circle cx="334" cy="334" r="30" fill="{{ icon_paper }}"/>
  <circle cx="256" cy="256" r="48" fill="{{ icon_paper }}"/>
  <circle cx="256" cy="256" r="22" fill="{{ icon_main_end }}"/>
</svg>
