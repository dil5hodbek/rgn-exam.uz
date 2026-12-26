import { describe, expect, it } from "vitest";
import {
  blankValues, exerciseProgress, interactionOptions, usedBankOptions, usesBank, withBlank,
  type AnswerValue, type ApiQuestion, type Exercise,
} from "./exam-helpers";
import { answersOutsideBox, optionLetter, splitWordBox } from "./question-alternatives";

const question = (id: string, prompt: string, extra: Partial<ApiQuestion> = {}): ApiQuestion =>
  ({ id, prompt, options: [], points: 1, is_example: false, ...extra });
const bank = (questions: ApiQuestion[], interaction: Exercise["interaction"]): Exercise => ({
  id: "e", type: "gap_fill", title: "", instructions: "", questions,
  section: { id: "s", title: "", tasks: [] }, interaction,
});

describe("word bank with no words", () => {
  it("is answered by typing, never by an empty box", () => {
    expect(usesBank(bank([], { kind: "word_bank", options: [] }))).toBe(false);
    expect(usesBank(bank([], { kind: "matching" }))).toBe(false);
    expect(usesBank(bank([], { kind: "word_bank", options: ["a", "b"] }))).toBe(true);
  });

  it("finds the words wherever an older import stored them", () => {
    const labels = (interaction: Exercise["interaction"]) => interactionOptions(bank([], interaction)).map((o) => o.label);
    expect(labels({ kind: "word_bank", words: ["a", "b"] })).toEqual(["a", "b"]);
    expect(labels({ kind: "word_bank", word_box: ["c", "d"] })).toEqual(["c", "d"]);
    // A typed exercise only shows its box; it must not become a drag bank.
    expect(labels({ kind: "guided_input", word_box: ["c", "d"] })).toEqual([]);
  });
});

describe("used words", () => {
  const used = (questions: ApiQuestion[], answers: Record<string, AnswerValue>, options: string[]) =>
    [...usedBankOptions(bank(questions, { kind: "word_bank", options, reuse_options: false }), answers)];

  it("does not cross out a word that is only part of the example sentence", () => {
    const example = question("x", "The other man is ___ .", { is_example: true, example_answer: "angry" });
    expect(used([example], {}, ["he", "is", "angry"])).toEqual(["angry"]);
  });

  it("counts every blank of a sentence", () => {
    expect(used([question("a", "___ and ___")], { a: "salt, pepper" }, ["salt", "pepper", "oil"]).sort()).toEqual(["pepper", "salt"]);
  });

  it("matches an example by its label when options are lettered", () => {
    const exercise = bank([question("x", "1", { is_example: true, example_answer: "a" })], {
      kind: "matching", options: [{ value: "a", label: "one" }, { value: "b", label: "two" }],
    });
    expect([...usedBankOptions(exercise, {})]).toEqual(["a"]);
  });
});

describe("blanks", () => {
  it("keeps one value per blank", () => {
    expect(blankValues("Have, ever sent", 2)).toEqual(["Have", "ever sent"]);
    expect(blankValues("", 2)).toEqual(["", ""]);
    expect(withBlank("", 2, 1, "sent")).toBe(", sent");
    expect(withBlank(", sent", 2, 0, "Have")).toBe("Have, sent");
  });

  it("is unanswered again once every blank is empty", () => {
    expect(withBlank("Have, ", 2, 0, "")).toBe("");
  });

  it("lets a single blank hold a comma, but not one of several", () => {
    expect(blankValues("yes, I do", 1)).toEqual(["yes, I do"]);
    expect(withBlank("", 1, 0, "yes, I do")).toBe("yes, I do");
    expect(withBlank("", 2, 0, "a,b")).toBe("ab, ");
  });
});

describe("exerciseProgress", () => {
  const exercise = bank([question("a", "___"), question("b", "___ ___"), question("x", "", { is_example: true })], { kind: "guided_input" });
  it("tells empty, started and finished apart", () => {
    expect(exerciseProgress(exercise, {})).toEqual({ done: 0, total: 2, state: "empty" });
    expect(exerciseProgress(exercise, { a: "x" })).toEqual({ done: 1, total: 2, state: "started" });
    expect(exerciseProgress(exercise, { a: "x", b: "y, z" })).toEqual({ done: 2, total: 2, state: "done" });
  });
});

describe("admin word box", () => {
  it("reads words separated by lines, commas, slashes or wide spaces", () => {
    expect(splitWordBox("angry, ice cream\nbread / tea   Angry")).toEqual(["angry", "ice cream", "bread", "tea"]);
  });

  it("reports answers the box does not have", () => {
    expect(answersOutsideBox("salt, Pepper", ["salt", "pepper"])).toEqual([]);
    expect(answersOutsideBox("sugar", ["salt", "pepper"])).toEqual(["sugar"]);
  });

  it("maps a stored match to the letter the editor will save", () => {
    const options = [{ value: "James", label: "James" }, "Anna", { value: "c", label: "Tom" }];
    expect(optionLetter(options, "James")).toBe("a");
    expect(optionLetter(options, "Anna")).toBe("b");
    expect(optionLetter(options, "c")).toBe("c");
    expect(optionLetter(options, "zzz")).toBeUndefined();
  });
});
