import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SingleSelectMenu } from './SingleSelectMenu';

const OPTIONS = [
  { value: 'a', label: 'Alpha' },
  { value: 'b', label: 'Beta' },
  { value: 'c', label: 'Gamma' },
];

function setup(options = OPTIONS) {
  const onSelect = vi.fn();
  render(<SingleSelectMenu testId="s" label="Pick" emptyLabel="Nothing" options={options} onSelect={onSelect} />);
  return onSelect;
}

describe('SingleSelectMenu', () => {
  it('shows no list before the button is pressed', () => {
    setup();
    expect(screen.queryByRole('menu')).toBeNull();
    expect(screen.queryByTestId('s-option-a')).toBeNull();
  });

  it('shows three rows after pressing the button', async () => {
    setup();
    fireEvent.click(screen.getByTestId('s-button'));
    expect(await screen.findAllByRole('menuitem')).toHaveLength(3);
  });

  it('calls onSelect once with the value and closes the list', async () => {
    const onSelect = setup();
    fireEvent.click(screen.getByTestId('s-button'));
    fireEvent.click(await screen.findByTestId('s-option-b'));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith('b');
    expect(screen.queryByRole('menu')).toBeNull();
  });

  it('shows emptyLabel when there are no options', async () => {
    setup([]);
    fireEvent.click(screen.getByTestId('s-button'));
    expect((await screen.findByTestId('s-empty')).textContent).toBe('Nothing');
  });
});
