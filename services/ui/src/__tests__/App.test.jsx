import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { getApiBaseUrl } from '../api';
import { VerdictCard } from '../components/VerdictCard';
import { App } from '../App';

describe('M1 Web UI Components', () => {
  it('resolves runtime API URL from window.__APP_CONFIG__ without hardcoding localhost', () => {
    window.__APP_CONFIG__ = { API_BASE_URL: 'https://cluster.example/api/' };
    expect(getApiBaseUrl()).toBe('https://cluster.example/api');
    window.__APP_CONFIG__ = { API_BASE_URL: '/api' };
  });

  it('renders VerdictCard with gates, scores, evidence, challenge and what-if buttons', () => {
    const onChallenge = vi.fn();
    const onWhatIf = vi.fn();
    const sampleVerdict = {
      idea_id: 'idea_42',
      version: 1,
      run_id: 'run_42',
      verdict: 'GO',
      stability: 'BORDERLINE',
      score: 70.5,
      confidence: 0.78,
      gates: { evidence: 'pass', feasibility: 'pass', risk: 'pass', duplicate: 'pass' },
      gate_details: {},
      weights: { demand_pain: 15, competition: 15, differentiation: 15, feasibility: 25, risk: 10, learning: 20 },
      thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
      scores: [
        { dimension: 'demand_pain', score: 3.5, confidence: 0.8, evidence_ids: ['card_1#c0'], reason: 'Strong need', rubric_version: 'demand_pain@v1', model: 'm10' },
        { dimension: 'competition', score: 2.0, confidence: 0.8, evidence_ids: ['card_2#c0'], reason: 'Crowded', rubric_version: 'competition@v1', model: 'm10' },
      ],
      weakest_dimension: 'competition',
      what_would_make_go: [
        { change: 'Raise competition from 2.0 to 3.0', dimension: 'competition', target_score: 3.0, new_score: 73.5, new_verdict: 'GO', new_stability: 'STABLE' },
      ],
      sensitivity: { runs: 14, flipped: 2 },
      versions: { engine: 'm11@v1', rubrics: 'r1', profile_weights: 'w1' },
    };

    render(
      <VerdictCard
        verdict={sampleVerdict}
        evidenceMap={{ 'card_1#c0': { url: 'https://news.ycombinator.com', source: 'hackernews', quote: 'Slow SQL diffs' } }}
        onChallenge={onChallenge}
        onApplyWhatIf={onWhatIf}
      />
    );

    expect(screen.getByTestId('verdict-badge')).toHaveTextContent('GO');
    expect(screen.getByTestId('stability-badge')).toHaveTextContent('BORDERLINE');
    expect(screen.getByText(/70\.5 \/ 100/)).toBeInTheDocument();

    fireEvent.click(screen.getAllByText('Challenge')[0]);
    expect(onChallenge).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByText(/Apply & Create v2/));
    expect(onWhatIf).toHaveBeenCalledWith('competition', 3.0);
  });

  it('renders INSUFFICIENT_EVIDENCE explanation panel without guessing', () => {
    const insuffVerdict = {
      idea_id: 'idea_thin',
      version: 1,
      run_id: 'run_thin',
      verdict: 'INSUFFICIENT_EVIDENCE',
      stability: 'BORDERLINE',
      score: 40.0,
      confidence: 0.35,
      gates: { evidence: 'fail', feasibility: 'pass', risk: 'pass', duplicate: 'pass' },
      gate_details: { evidence: 'Need >= 3 independent sources on >= 2 platforms' },
      insufficient_reasons: ['Only 1 source found'],
      weights: {},
      thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
      scores: [],
      weakest_dimension: 'demand_pain',
      what_would_make_go: [],
      sensitivity: { runs: 0, flipped: 0 },
      versions: { engine: 'm11@v1', rubrics: 'r1', profile_weights: 'w1' },
    };
    render(<VerdictCard verdict={insuffVerdict} />);
    expect(screen.getByTestId('insufficient-panel')).toBeInTheDocument();
    expect(screen.getByText(/Only 1 source found/)).toBeInTheDocument();
  });

  it('renders login screen when unauthenticated', () => {
    localStorage.clear();
    render(<App />);
    expect(screen.getByText(/Idea Generator with Go \/ No-Go/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Log In/i })).toBeInTheDocument();
  });
});
