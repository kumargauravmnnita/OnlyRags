import { Calendar, GitBranch } from "lucide-react";

const ENTITY_RE = /\b(?:CR|EMP|PAY|TXN|AG|DMCA|INC|PRJ|MSG|EML)-\d+\b/gi;
const DATE_RE =
  /\b(202[4-7]-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?)\b/;

export function extractTimelineData(sources = []) {
  const entityMap = new Map();
  const events = [];

  for (const src of sources) {
    const text = `${src.title || ""}\n${src.content || ""}`;
    const entities = Array.from(
      new Set((text.match(ENTITY_RE) || []).map((e) => e.toUpperCase())),
    );

    for (const eid of entities) {
      if (!entityMap.has(eid)) {
        entityMap.set(eid, { id: eid, count: 0, citations: [] });
      }
      const entry = entityMap.get(eid);
      entry.count += 1;
      if (!entry.citations.includes(src.citation)) {
        entry.citations.push(src.citation);
      }
    }

    const dateMatch = text.match(DATE_RE);
    events.push({
      citation: src.citation,
      sourceType: src.source_type,
      title: src.title,
      timestamp: dateMatch ? dateMatch[1] : null,
      entities: entities.slice(0, 5),
      source: src,
    });
  }

  const dated = events
    .filter((e) => e.timestamp)
    .sort((a, b) => a.timestamp.localeCompare(b.timestamp));
  const undated = events.filter((e) => !e.timestamp);

  return {
    entities: Array.from(entityMap.values()).sort((a, b) => b.count - a.count),
    timeline: [...dated, ...undated],
  };
}

export default function EntityTimeline({ sources = [], onOpenSource }) {
  const { entities, timeline } = extractTimelineData(sources);

  if (!sources.length) {
    return (
      <div className="timeline-empty">
        <p>Run an investigation to view extracted entities and event chronology.</p>
      </div>
    );
  }

  return (
    <div className="entity-timeline-view">
      {entities.length > 0 && (
        <div className="entity-graph-section">
          <div className="timeline-section-title">
            <GitBranch size={14} />
            <span>Extracted Entities ({entities.length})</span>
          </div>
          <div className="entity-pill-grid">
            {entities.map((ent) => (
              <button
                key={ent.id}
                type="button"
                className="entity-node-pill"
                onClick={() => {
                  const first = sources.find((s) => s.citation === ent.citations[0]);
                  if (first) onOpenSource(first);
                }}
                title={`Referenced in ${ent.citations.join(", ")}`}
              >
                <strong>{ent.id}</strong>
                <span>{ent.count} src</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="timeline-section">
        <div className="timeline-section-title">
          <Calendar size={14} />
          <span>Chronological Evidence ({timeline.length})</span>
        </div>
        <div className="timeline-list">
          {timeline.map((item, idx) => (
            <button
              key={`${item.citation}-${idx}`}
              type="button"
              className="timeline-item"
              onClick={() => onOpenSource(item.source)}
            >
              <span className="timeline-dot" />
              <div className="timeline-body">
                <div className="timeline-top">
                  <span className="timeline-date">
                    {item.timestamp || "Undated / Reference"}
                  </span>
                  <span className="timeline-cite">{item.citation}</span>
                </div>
                <div className="timeline-title">{item.title}</div>
                {item.entities.length > 0 && (
                  <div className="timeline-entities">
                    {item.entities.map((eid) => (
                      <span key={eid} className="timeline-entity-tag">
                        {eid}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
