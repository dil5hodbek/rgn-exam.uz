import { cookies } from "next/headers";
import { LANG_COOKIE, parseLang, type Lang } from "./lang";

export async function getLang(): Promise<Lang> {
  return parseLang((await cookies()).get(LANG_COOKIE)?.value);
}

// Server-component counterpart of useLang().t
export async function getT() {
  const lang = await getLang();
  return (uz: string, en: string) => (lang === "uz" ? uz : en);
}
