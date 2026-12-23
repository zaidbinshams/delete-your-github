/** Shows text with `backticked` parts as code, the way the API marks repo names. */
export default function RichText({ text }: { text: string }) {
  // Splitting on a captured group puts the backticked parts at odd positions.
  return text
    .split(/`([^`]+)`/)
    .map((part, index) => (index % 2 === 1 ? <code key={index}>{part}</code> : part))
}
