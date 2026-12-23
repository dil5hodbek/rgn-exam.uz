import { describe, expect, it } from "vitest";
import { isSafeUrl, sanitizeHtml } from "./sanitize";

describe("isSafeUrl", () => {
  it.each(["/uploads/a.png", "a.png", "https://x.uz/a", "mailto:a@b.uz", "data:image/png;base64,AA"])("allows %s", (url) => {
    expect(isSafeUrl(url)).toBe(true);
  });
  it.each(["javascript:alert(1)", " JaVa\nScript:alert(1)", "vbscript:x", "data:text/html,<b>", "data:image/svg+xml;base64,AA"])("blocks %s", (url) => {
    expect(isSafeUrl(url)).toBe(false);
  });
});

describe("sanitizeHtml without a DOM", () => {
  it("falls back to plain text", () => {
    expect(sanitizeHtml("<p onclick=alert(1)>Hi</p><img src=x onerror=alert(1)")).toBe("Hi");
  });
});
