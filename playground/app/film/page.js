export const metadata = { title: 'Launch film · Slop Sans' };

export default function Film() {
  return (
    <main className="film">
      <header>
        <h1>Slop Sans</h1>
        <a href="/">Try Slop Sans →</a>
      </header>
      <video aria-label="Slop Sans launch film" controls preload="none" playsInline poster="/poster.jpg" src="/Less.mp4">
        <track kind="captions" srcLang="en" label="English" src="/Less.vtt" />
      </video>
      <small>
        <a href="/benchmarks/">HAPE benchmark</a> · 485 pairs after overlap filtering. Music by Punch Deck, <a href="https://punchdeck.bandcamp.com/track/flow-state">“Flow State”</a> (<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>), edited for timing and volume. Passage scores distilled from{' '}
        <a href="https://huggingface.co/ecogpt/dualdet-v3-9b">DualDet-v3-9B</a> by{' '}
        <a href="https://ecogpt.com">EcoGPT</a>.
      </small>
    </main>
  );
}
