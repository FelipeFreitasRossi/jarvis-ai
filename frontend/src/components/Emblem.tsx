/**
 * Monograma: a inicial do nome dentro de um anel fino, com um arco na cor do
 * orbe (ecoa os anéis do núcleo). Funciona para qualquer nome escolhido.
 */
export function Emblem({ name, size = 36 }: { name: string; size?: number }) {
  const initial = (name.trim()[0] ?? "J").toUpperCase();
  return (
    <svg className="emblem" width={size} height={size} viewBox="0 0 40 40" aria-hidden="true">
      <circle cx="20" cy="20" r="18.5" className="emblem__ring" />
      <path d="M20 1.5 A18.5 18.5 0 0 1 38.5 20" className="emblem__arc" />
      <circle cx="38.5" cy="20" r="1.6" className="emblem__tip" />
      <text x="20" y="20.5" textAnchor="middle" dominantBaseline="central" className="emblem__letter">
        {initial}
      </text>
    </svg>
  );
}
