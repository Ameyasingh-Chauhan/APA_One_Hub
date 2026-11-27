import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { Button, Card, EmptyState } from '@/components/ui';
import { homePathFor, useAuth } from '@/store/auth';

export default function NotFound() {
  const user = useAuth((s) => s.user);
  return (
    <Card className="mx-auto max-w-lg">
      <EmptyState icon={<Compass size={22} />} title="We couldn't find that page"
        body="The link may be out of date, or the item may belong to another account."
        action={<Link to={homePathFor(user)}><Button>Go to home</Button></Link>} />
    </Card>
  );
}
