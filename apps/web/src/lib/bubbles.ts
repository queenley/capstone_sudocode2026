// An assistant reply as the chat shows it: a few short bubbles, as a person types on Zalo or Messenger, instead of
// one block. Only the display is split: the reply's text (the trace, the transcript, the keys of the steps and
// references kept under it) stays one string.

/** A bubble grows to about this many characters before the next sentence starts a new one. */
export const BUBBLE_CHARS = 160;
/** A question gets its own bubble once what the reply said before it is this long: what the customer must answer
 *  then stands apart. */
const QUESTION_APART = 60;

/** The end of a sentence: . ! ? or … (and a closing quote or bracket), space, then a capital or a digit. */
const SENTENCE_END = /([.!?…]["”')\]]?)\s+(?=[\p{Lu}\d"“(])/gu;
/** "TP. HCM", "Q. 7", "P. Bến Nghé": a one- or two-capital abbreviation, not the end of a sentence ("COD." is). */
const ABBREVIATION = /(?:^|\s)\p{Lu}{1,2}\.$/u;

/** The sentences of one line, in order, none empty. */
export function sentences(line: string): string[] {
  const out: string[] = [];
  let start = 0;
  for (const match of line.matchAll(SENTENCE_END)) {
    const end = match.index! + match[1].length;
    if (ABBREVIATION.test(line.slice(start, end))) continue;
    out.push(line.slice(start, end).trim());
    start = end;
  }
  out.push(line.slice(start).trim());
  return out.filter(Boolean);
}

/** *text* as bubbles: every paragraph (lines apart by a blank line) apart, and its sentences packed up to
 *  {@link BUBBLE_CHARS}, a line break kept where the line ended, so a short list stays one bubble. A sentence is
 *  never cut. Packing only ever adds to the last bubble, so a reply streamed sentence by sentence never reflows the
 *  bubbles already shown. The Zalo channel splits the same way (ai_agent_service/runtime/zalo.py, ``bubbles``). */
export function bubbles(text: string): string[] {
  const out: string[] = [];
  let said = 0;
  for (const paragraph of text.split(/\r?\n[ \t]*\r?\n/)) {
    let current = "";
    for (const line of paragraph.split(/\r?\n/)) {
      sentences(line).forEach((sentence, k) => {
        const joint = k === 0 ? "\n" : " ";
        const apart =
          current &&
          (current.length + joint.length + sentence.length > BUBBLE_CHARS ||
            (sentence.endsWith("?") && said >= QUESTION_APART));
        if (apart) {
          out.push(current);
          current = sentence;
        } else {
          current = current ? current + joint + sentence : sentence;
        }
        said += sentence.length + 1;
      });
    }
    if (current) out.push(current);
  }
  return out;
}
