const ID = /^[A-Za-z0-9_-]{11}$/;
export type ParsedYouTube = { videoId?: string; playlistId?: string; canonicalUrl: string; isPlaylist: boolean };
export function parseYouTubeUrl(raw: string): ParsedYouTube {
  let u: URL;
  try { u = new URL(raw.trim()); } catch { throw new Error("Enter a valid YouTube URL."); }
  const host = u.hostname.toLowerCase().replace(/^www\./, "");
  if (!["youtube.com","m.youtube.com","youtu.be","music.youtube.com","youtube-nocookie.com"].includes(host)) throw new Error("Xiooy supports YouTube URLs only.");
  let videoId: string | undefined;
  if (host === "youtu.be") videoId = u.pathname.split("/").filter(Boolean)[0];
  else {
    const parts = u.pathname.split("/").filter(Boolean);
    if (u.pathname === "/watch") videoId = u.searchParams.get("v") || undefined;
    else if (["shorts","embed","live","v"].includes(parts[0] || "")) videoId = parts[1];
  }
  const playlistId = u.searchParams.get("list") || undefined;
  if (videoId && !ID.test(videoId)) throw new Error("That YouTube video ID is not valid.");
  if (!videoId && !playlistId) throw new Error("Use a YouTube video or playlist URL.");
  const canonicalUrl = videoId ? `https://www.youtube.com/watch?v=${videoId}${playlistId ? `&list=${encodeURIComponent(playlistId)}` : ""}` : `https://www.youtube.com/playlist?list=${encodeURIComponent(playlistId!)}`;
  return { videoId, playlistId, canonicalUrl, isPlaylist: !!playlistId };
}
