export const derivePatternTitle = (text: string, index: number, maxLength = 60) => {
  const trimmed = text.trim();
  const sentences = trimmed
    .split(/[.!?]/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);
  const first = sentences[0] ?? trimmed;
  if (!first) {
    return `Pattern ${index + 1}`;
  }
  return first.length > maxLength ? `${first.slice(0, maxLength)}…` : first;
};

export const derivePatternDescription = (text: string) => {
  const trimmed = text.trim();
  const sentences = trimmed
    .split(/[.!?]/)
    .map((sentence) => sentence.trim())
    .filter(Boolean);
  if (sentences.length > 1) {
    return sentences.slice(1).join(". ").trim();
  }
  return trimmed;
};
