/**
 * Kannada orthographic-syllable (akshara) and Intl.Segmenter grapheme utilities.
 *
 * Difference between Intl.Segmenter('kn', { granularity: 'grapheme' }) and Python akshara.py:
 * - Unicode UAX #29 extended grapheme clusters split *after* Virama (U+0CCD), so a conjunct like
 *   "ಕನ್ನಡ" (ka-nna-da) yields 4 graphemes ["ಕ", "ನ್", "ನ", "ಡ"] (5 codepoints).
 * - Kannada orthographic syllables (aksharas) keep virama-joined consonant clusters together as one
 *   unit, yielding 3 aksharas ["ಕ", "ನ್ನ", "ಡ"], and similarly 3 for "ಸ್ವಾತಂತ್ರ್ಯ" (vs 6 graphemes,
 *   11 codepoints).
 * - Always use `truncateByGrapheme` (or CSS `text-overflow: ellipsis`) rather than `String.slice`
 *   so Kannada conjuncts and vowel signs are never severed mid-cluster.
 */

export const AKSHARA_VS_GRAPHEME_NOTE =
  "Intl.Segmenter('kn', {granularity:'grapheme'}) follows UAX #29 and splits after virama (U+0CCD), " +
  "producing 4 graphemes for 'ಕನ್ನಡ' and 6 for 'ಸ್ವಾತಂತ್ರ್ಯ'; orthographic akshara segmentation keeps " +
  "virama conjuncts together, producing 3 aksharas for both.";

const KANNADA_AKSHARA_RE =
  /(?:[\u0C95-\u0CB9\u0CDE]\u0CBC?(?:\u0CCD\u200D?[\u0C95-\u0CB9\u0CDE]\u0CBC?)*(?:\u0CCD[\u200C\u200D]?|[\u0CBE-\u0CCC\u0CE2\u0CE3][\u0CD5\u0CD6\u0CC2]?)?[\u0C81-\u0C83\u0CBD]*)|(?:[\u0C85-\u0C94\u0CE0\u0CE1][\u0C81-\u0C83\u0CBD]*)/g;

export function segmentGraphemesKn(text: string): string[] {
  if (!text) return [];
  if (typeof Intl !== "undefined" && "Segmenter" in Intl) {
    const seg = new Intl.Segmenter("kn", { granularity: "grapheme" });
    return Array.from(seg.segment(text), (s) => s.segment);
  }
  return Array.from(text);
}

export function segmentAksharasKn(text: string): string[] {
  if (!text) return [];
  const out: string[] = [];
  let lastIdx = 0;
  KANNADA_AKSHARA_RE.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = KANNADA_AKSHARA_RE.exec(text)) !== null) {
    if (m.index > lastIdx) {
      out.push(...segmentGraphemesKn(text.slice(lastIdx, m.index)));
    }
    out.push(m[0]);
    lastIdx = m.index + m[0].length;
  }
  if (lastIdx < text.length) {
    out.push(...segmentGraphemesKn(text.slice(lastIdx)));
  }
  return out;
}

export function countCodepoints(text: string): number {
  return text.length;
}

export function countGraphemes(text: string): number {
  return segmentGraphemesKn(text).length;
}

export function countAksharas(text: string): number {
  return segmentAksharasKn(text).length;
}

export function truncateByGrapheme(text: string, maxGraphemes: number): string {
  const graphemes = segmentGraphemesKn(text);
  if (graphemes.length <= maxGraphemes) return text;
  return graphemes.slice(0, Math.max(0, maxGraphemes)).join("") + "…";
}
