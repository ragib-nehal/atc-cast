const spanIsValid = (span, size) => Array.isArray(span) && span.length === 2 &&
  span.every(Number.isInteger) && span[0] >= 0 && span[0] < span[1] && span[1] <= size;

export function transcriptPieces(result, selected) {
  // A selected clause from the understanding layer highlights its own span.
  if (selected && typeof selected === 'object' && Array.isArray(selected.span)) {
    return piecesFor(result.transcript_raw, [selected.span]);
  }
  const text = Array.from(result.transcript_raw);
  const command = result.commands[0];
  const spans = result.status !== 'explained' ? [] : {
    callsign: [result.callsign?.span],
    instruction: [command?.span],
    value: [command?.value_span],
  }[selected] ?? [];
  const usable = spans.filter((span) => spanIsValid(span, text.length));
  const boundaries = [...new Set([0, text.length, ...usable.flat()])].sort((a, b) => a - b);
  return boundaries.slice(1).map((end, index) => {
    const start = boundaries[index];
    return {
      text: text.slice(start, end).join(''),
      highlighted: usable.some(([from, to]) => from <= start && end <= to),
    };
  });
}

function piecesFor(raw, spans) {
  const text = Array.from(raw);
  const usable = spans.filter((span) => spanIsValid(span, text.length));
  const boundaries = [...new Set([0, text.length, ...usable.flat()])].sort((a, b) => a - b);
  return boundaries.slice(1).map((end, index) => {
    const start = boundaries[index];
    return { text: text.slice(start, end).join(''), highlighted: usable.some(([from, to]) => from <= start && end <= to) };
  });
}

export function explanationParts(result) {
  if (result.status !== 'explained' || result.commands.length !== 1) return null;
  const parts = /^(The controller (?:confirms radar contact and )?tells )(.+?)( to )(.+)(\.)$/.exec(result.explanation || '');
  // The sentence uses the written callsign ("CSA 827"); the transcript keeps the spoken raw text.
  const shown = result.callsign?.written ?? result.callsign?.raw;
  return parts?.[2] === shown ? parts.slice(1) : null;
}

export function instructionValueParts(instruction, command) {
  const values = [...instruction.matchAll(/\b\d[\d,]*°?/g)];
  if (values.length !== 1) return null;
  const [match] = values;
  if (Number(match[0].replaceAll(',', '').replace('°', '')) !== command.value) return null;
  return [instruction.slice(0, match.index), match[0], instruction.slice(match.index + match[0].length)];
}
