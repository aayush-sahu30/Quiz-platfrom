// Shown after a question closes (and at the end). Everything here is revealed only after close.
const letter = (i) => String.fromCharCode(65 + i);

// Highlighted by POSITION (myRank), not by matching the student's name against the row's
// name. Two students can share a display name (a common case with first names), and matching
// by name would wrongly highlight both of their rows as "you". A rank is unique per student,
// so this cannot happen. myRank is the student's own rank even if they are outside the
// visible Top 20 — in that case no row matches and nothing is highlighted, which is correct.
export function Standings({ top, myRank }) {
  if (!top?.length) return null;
  return (
    <ol className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-white">
      {top.map(([name, score], i) => (
        <li
          key={`${i}-${name}`}
          className={`flex items-center gap-3 px-4 py-2.5 ${i + 1 === myRank ? "bg-accent/10 font-semibold" : ""}`}
        >
          <span className="w-7 text-right tabular-nums text-muted">{i + 1}</span>
          <span className="flex-1 truncate">{name}</span>
          <span className="tabular-nums">{score}</span>
        </li>
      ))}
    </ol>
  );
}

export default function Result({ result, own, top, question, final, onLeave }) {
  const answered = result && result.ans !== null && result.ans !== undefined;
  const correctText = result?.co != null ? `${letter(result.co)}${question?.o?.[result.co] ? `. ${question.o[result.co]}` : ""}` : "";

  return (
    <section className="space-y-5">
      {final && <h2 className="text-2xl font-bold">Quiz finished</h2>}

      {result && (
        <div
          className={`rounded-xl border px-5 py-4 ${
            !answered ? "border-line bg-white" : result.ok ? "border-good bg-good/10" : "border-bad bg-bad/10"
          }`}
        >
          <p className="text-lg font-semibold">
            {!answered ? "No answer submitted" : result.ok ? `Correct, +${result.pts} points` : "Not this time"}
          </p>
          {correctText && <p className="mt-1 text-muted">Correct answer: {correctText}</p>}
        </div>
      )}

      <div className="flex gap-4">
        <div className="flex-1 rounded-xl border border-line bg-white px-5 py-4">
          <p className="text-sm text-muted">Your score</p>
          <p className="text-3xl font-bold tabular-nums">{own.sc}</p>
        </div>
        <div className="flex-1 rounded-xl border border-line bg-white px-5 py-4">
          <p className="text-sm text-muted">Your rank</p>
          <p className="text-3xl font-bold tabular-nums">{own.rk ?? "–"}</p>
        </div>
      </div>

      <div>
        <h3 className="mb-2 font-semibold">Top 20</h3>
        <Standings top={top} myRank={own.rk} />
      </div>

      {final ? (
        <button onClick={onLeave} className="w-full rounded-lg border border-line bg-white px-4 py-3 font-semibold">
          Leave quiz
        </button>
      ) : (
        <p className="text-center text-muted">Waiting for the next question…</p>
      )}
    </section>
  );
}
