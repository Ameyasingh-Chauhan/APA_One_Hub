import { NewApplicationWizard } from '@/components/intake/NewApplicationWizard';

/** Customer: buy or renew insurance. Same journey as the broker's, minus the customer step. */
export default function Buy() {
  return <NewApplicationWizard mode="customer" />;
}
