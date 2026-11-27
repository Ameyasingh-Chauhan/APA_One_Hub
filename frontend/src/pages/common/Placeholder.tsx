import { Link } from 'react-router-dom';
import { Construction } from 'lucide-react';
import { Button, Card, EmptyState } from '@/components/ui';
import { useEntrance } from '@/lib/hooks';
import { PageHeader } from './PageHeader';

/** A screen that is planned but not built yet. It says so plainly instead of rendering a
 *  broken control (docs/09 working rule 3). */
export function Placeholder({ title, subtitle, phase, what, back }: {
  title: string;
  subtitle?: string;
  phase: number;
  what: string;
  back?: { to: string; label: string };
}) {
  const ref = useEntrance<HTMLDivElement>();
  return (
    <div ref={ref}>
      <PageHeader title={title} subtitle={subtitle} />
      <Card data-enter>
        <EmptyState
          icon={<Construction size={22} />}
          title={`Arrives in build phase ${phase}`}
          body={what}
          action={back && <Link to={back.to}><Button variant="outline">{back.label}</Button></Link>}
        />
      </Card>
    </div>
  );
}
