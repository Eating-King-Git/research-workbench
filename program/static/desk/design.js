const drawings={
 home:'M3 3h7v9H3zM14 3h7v5h-7zM3 16h7v5H3zM14 12h7v9h-7z',
 ask:'M8 10a4 4 0 1 1 6 3.5c-1.3.7-2 1-2 2.5M12 19h.01M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0',
 exp:'M9 3h6M10 3v6l-6 9a2 2 0 0 0 1.7 3h12.6a2 2 0 0 0 1.7-3L14 9V3M7 14h10',
 paper:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
 note:'M11 4H5a2 2 0 0 0-2 2v13q0 2 2 2h13q2 0 2-2v-6M18 3l3 3-10 10-4 1 1-4z',
 history:'M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v6l4 2',
 go:'M5 12h14m-6-6 6 6-6 6',back:'M20 12H4m6-6-6 6 6 6',next:'M9 6l6 6-6 6',up:'M6 18L18 6M6 6h12v12',
 find:'M16.5 16.5L21 21M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
 menu:'M3 5h18M3 12h18M3 19h18',close:'M5 5l14 14M5 19L19 5',compare:'M3 20h18M6 16V9M12 16V4M18 16v-5',
 group:'M4 16 12 7l8 9H4M15 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M7 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M23 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 layer:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l4 2',
 focus:'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5',tool:'M4 7h16M4 17h16M8 4v6M16 14v6'
};
const ico=k=>`<svg class="sym" viewBox="0 0 24 24" aria-hidden="true"><path d="${drawings[k]}"/></svg>`;
const logo=`<svg viewBox="0 0 34 36" fill="none" aria-hidden="true"><path fill="#a5e2cd" d="M2 5l13 6v22L2 26z"/><path d="M18 11l14-7v22l-14 7z" fill="#e2f6e9"/><path d="M6 2l10 5 9-5-9 2z" fill="#88c7b3"/><path d="M6 12l6 3m-6 2 6 3m10-5 6-3m-6 8 6-3" stroke="#295653" stroke-width="1.6"/></svg>`;
const art=`<svg class="art" viewBox="0 0 302 262" fill="none" role="img" aria-label="三人协作阅读 / Team reading">
<defs>
<pattern id="wb-grid" x="0" y="0" width="52" height="30" patternUnits="userSpaceOnUse"><path d="M0 0L52 30M52 0L0 30" stroke="#a9e3ce" opacity=".18" stroke-width=".7"/></pattern>
<linearGradient id="wb-fade"><stop stop-color="white" stop-opacity="0"/><stop offset=".42" stop-color="white"/><stop offset="1" stop-color="white" stop-opacity=".6"/></linearGradient>
<mask id="wb-mask"><rect x="0" y="0" width="302" height="262" fill="url(#wb-fade)"/></mask>
<linearGradient id="wb-shirt" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#ceffdf"/><stop offset="1" stop-color="#69c3aa"/></linearGradient>
</defs>
<g mask="url(#wb-mask)"><rect x="0" y="0" width="302" height="262" fill="url(#wb-grid)"/></g>
<path d="M27 165 Q122 92 239 144 Q313 179 266 212 Q204 253 89 225 Q-15 200 27 165Z" fill="#92d8c8" fill-opacity=".06" stroke="#99ceba" stroke-opacity=".63" stroke-dasharray="5 5"/>
<ellipse cx="111" cy="166" rx="89" ry="42" transform="rotate(-18 111 166)" stroke="#b3f2d6" stroke-width="1.4" fill="#94d6c6" fill-opacity=".10"/>
<g stroke="#afe8cb" stroke-width="1.6"><path d="M67 183L153 144"/><path d="M67 183L231 201L153 144" stroke="#f3cf85" stroke-dasharray="4 5"/></g>
<g fill="#b9e7cc" opacity=".24"><ellipse cx="70" cy="183" rx="24" ry="7"/><ellipse cx="154" cy="145" rx="22" ry="6"/></g><ellipse cx="230" cy="201" rx="23" ry="7" fill="#e6c876" opacity=".19"/>
<g stroke="#153f3b" stroke-width="1.4" stroke-linejoin="round">
<g transform="translate(153 146)"><path d="M-11-46L-10-8L-17-6Q-20-1-8-1L-2-3L2-35L7-5L3-1Q4 3 15 0L15-8L12-47Z" fill="#a6d5be"/><path d="M-7-89L-5-80L-16-75Q-21-67-21-46Q-18-42-15-46L-11-64L-13-42Q0-37 13-42L11-66L17-49L22-52L17-73L5-81L6-89Z" fill="url(#wb-shirt)"/><path d="M-8-96Q-4-106 5-101Q13-97 7-86Q1-77-6-86Z" fill="#d2f2d7"/><path d="M-9-92Q-17-104-1-105Q12-104 9-91L3-96L-6-97Z" fill="#5da38c"/><path d="M-6-79L0-73L6-79M-14-48L-11-66M12-52L10-68" stroke="#448b77"/></g>
<g transform="translate(68 181)"><path d="M-14-47L-13-6L-18-2Q-19 3-5 0L-3-6L1-31L6-1Q8 3 19-1L12-7L14-49Z" fill="#7fbead"/><path d="M-8-87L-8-78L-16-73Q-22-64-20-44L-14-45L-11-62L-15-43Q-3-38 15-45L12-64L19-54L29-61L26-66L20-64L15-75L5-80L6-88Z" fill="url(#wb-shirt)"/><path d="M-8-97Q2-106 9-98Q13-82 4-81Q-4-81-9-90Z" fill="#d3f5d8"/><path d="M-7-86Q-21-103-3-105Q8-108 10-99L1-97L-4-87Z" fill="#4d9382"/><path d="M-8-78Q-3-72 6-79M-10-67L-15-44M15-45L11-65" stroke="#548b7d"/></g>
<g transform="translate(231 201)"><path d="M-11-47L-12-7L-19-2Q-20 2-6 0L0-36L6-4L2 0Q8 4 15 1L13-47Z" fill="#c8a461"/><path d="M-6-85L-6-79L-15-74L-20-60L-29-67L-32-60L-19-50L-12-59L-13-42Q0-35 14-42L12-60L17-44L22-45L17-70L6-79L5-88Z" fill="#f5cf82"/><path d="M-9-97Q-2-104 7-98L7-87Q3-78-6-84Z" fill="#ffe2a8"/><path d="M-10-92Q-14-104-1-105Q10-106 10-91L15-78L3-80L1-95Z" fill="#ba9158"/><path d="M-7-79L-2-74L6-80M-13-45L-12-62M13-46L12-62" stroke="#b78449"/></g></g>
<g font-family="Arial,sans-serif" font-weight="600" font-size="12" text-anchor="middle"><g fill="#c2e9d7"><text x="68" y="62">A</text><text x="153" y="28">B</text></g><g fill="#ffda94"><text x="230" y="83">C</text></g></g>
</svg>`;
const book=`<svg viewBox="0 0 320 245" class="art" fill="none" aria-hidden="true"><defs><pattern width="36" height="36" patternUnits="userSpaceOnUse" id="matrix"><circle r="1.4" cx="2" cy="2" fill="#99d8c4" opacity=".27"/></pattern></defs><rect width="320" height="245" fill="url(#matrix)"/><g fill="#1b564e" stroke="#79c5ad" stroke-width="1.3"><path d="M36 148l137-60 113 44-137 64z"/><path d="M36 133l137-60 113 44-137 64z"/><path fill="#326f63" d="M36 118l137-60 113 44-137 64z"/></g><g stroke="#acdfc7" stroke-width="2"><path d="M78 116l58-25m-44 30 80-35m-64 41 99-43"/><path d="M58 71l65-26 79 27 50-44"/></g><g fill="#ffdf98"><circle cx="58" cy="71" r="5"/><circle cx="123" cy="45" r="5"/><circle cx="202" cy="72" r="5"/><circle cx="252" cy="28" r="5"/><path d="M181 140l20-9 29 11-6 13-13-4z"/></g></svg>`;