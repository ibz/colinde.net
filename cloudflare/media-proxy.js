// Cloudflare Worker — serve the R2-backed audio same-origin.
//
// Route (add in the dashboard, Workers Routes, or via wrangler):
//   colinde.net/media/*
//
// It rewrites  colinde.net/media/<name>.mp3  ->  media.colinde.net/<name>.mp3,
// forwarding the Range header so the <audio> element can still seek (206), and
// pins a long cache. Presenting the audio under the main origin is what lets the
// homepage's full-file prefetch land in a cache the media element reuses, which
// is what keeps playback alive on a locked phone.
//
// media.colinde.net is a different hostname than this route, so there is no
// request loop.

export default {
  async fetch(request) {
    const url = new URL(request.url);
    // /media/<name>.mp3  ->  https://media.colinde.net/<name>.mp3
    const upstream =
      "https://media.colinde.net" +
      url.pathname.replace(/^\/media\//, "/") +
      url.search;

    const fwd = new Headers();
    const range = request.headers.get("Range");
    if (range) fwd.set("Range", range); // keep 206 / seeking
    const inm = request.headers.get("If-None-Match");
    if (inm) fwd.set("If-None-Match", inm);

    const resp = await fetch(upstream, {
      method: request.method,
      headers: fwd,
      cf: { cacheEverything: true, cacheTtl: 1209600 }, // 14d at the edge
    });

    const h = new Headers(resp.headers);
    h.set("Cache-Control", "public, max-age=1209600, immutable");
    h.set("Accept-Ranges", "bytes");
    return new Response(resp.body, { status: resp.status, headers: h }); // 200/206
  },
};
