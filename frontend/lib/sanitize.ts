// Strip anything script-like from admin-authored rich text before it is stored
// or rendered to students. The toolbar only ever emits simple formatting tags;
// this is defence in depth.
const BLOCKED_TAGS = "script,iframe,object,embed,link,meta,base,form,svg,math,template,noscript,style";
const URL_ATTRIBUTES = new Set(["href", "src", "action", "formaction", "xlink:href", "poster", "background"]);

export function isSafeUrl(value: string): boolean {
  // Browsers ignore whitespace and control characters inside a URL scheme.
  const url = value.replace(/[\u0000-\u0020\u007f-\u009f]/g, "").toLowerCase();
  const scheme = /^([a-z][a-z0-9+.-]*):/.exec(url)?.[1];
  if (!scheme) return true; // relative
  if (scheme === "data") return /^data:image\/(png|jpe?g|gif|webp);/.test(url);
  return ["http", "https", "mailto", "tel", "blob"].includes(scheme);
}

export function sanitizeHtml(html: string): string {
  if (!html) return "";
  // Without a DOM (server render) nothing can be parsed reliably: show plain
  // text. Every passage is fetched in the browser, so this is only a fallback.
  if (typeof DOMParser === "undefined") return html.replace(/<[^>]*>?/g, "");
  // Parsed the way the browser will parse it, so unquoted handlers, odd
  // spacing or nested tags can't slip past the way they can past a regex.
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll(BLOCKED_TAGS).forEach((element) => element.remove());
  doc.body.querySelectorAll("*").forEach((element) => {
    for (const { name, value } of [...element.attributes]) {
      const key = name.toLowerCase();
      if (key.startsWith("on") || key === "srcdoc" || (URL_ATTRIBUTES.has(key) && !isSafeUrl(value))) {
        element.removeAttribute(name);
      }
    }
  });
  return doc.body.innerHTML;
}

// True when the string carries real text (once tags are removed).
export function hasHtmlContent(html?: string | null): boolean {
  return Boolean(html && html.replace(/<[^>]*>/g, "").trim());
}
