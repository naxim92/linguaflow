/** Label/value pairs; whitespace between entries keeps region text readable as words. */
export function Facts({ items }: { items: [label: string, value: string | number][] }) {
  return (
    <dl className="facts">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt> <dd>{value}</dd>{' '}
        </div>
      ))}
    </dl>
  );
}
