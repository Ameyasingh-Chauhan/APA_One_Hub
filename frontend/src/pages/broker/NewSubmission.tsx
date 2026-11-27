import { NewApplicationWizard } from '@/components/intake/NewApplicationWizard';

/** Broker: start a submission. Type of business → new or renewal → customer or policy → documents → extraction. */
export default function NewSubmission() {
  return <NewApplicationWizard mode="broker" />;
}
