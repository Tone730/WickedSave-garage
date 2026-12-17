"""1.63.3 (moneyall): Money gets the same one-big-action hero every other mg3 tab already has (Ammo's Fill all ammo,
Consumables' Fill all consumables) - a single "Fill every balance" button that sets every balance input to its own
safe maximum (never the experimental extra-stacks figure unless that balance's own switch is already on), and a status
line saying how many balances aren't there yet. Static checks on ui/app.js and ui/i18n; no browser."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / 'ui' / 'app.js').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}

NEW = ['Fill every balance', 'Every balance is at its safe maximum.', '{0} balance can be filled.', '{0} balances can be filled.']


def between(a, b):
    i = JS.index(a)
    return JS[i:JS.index(b, i)]


class MoneyHero(unittest.TestCase):
    def test_hero_button_and_status_line(self):
        money = between('  function panelMoney(s) {', '  // ticking the bank')
        self.assertIn('data-act="mg3-money-all"', money)
        self.assertIn("${left ? '' : 'disabled'}", money)
        self.assertIn('id="mg3-money-status"', money)
        self.assertIn('Every balance is at its safe maximum.', money)
        self.assertIn("left === 1 ? '1 balance can be filled.'", money)
        self.assertIn('${nf.format(left)} balances can be filled.', money)

    def test_hero_markup_is_placed_before_the_cards(self):
        money = between('  function panelMoney(s) {', '  // ticking the bank')
        i, j = money.index('moneyHero'), money.index('mg3-money-top')
        self.assertLess(i, j)

    def test_left_counts_by_each_balances_own_max_never_an_unopened_stacks_cap(self):
        money = between('  function panelMoney(s) {', '  // ticking the bank')
        self.assertIn('const lim = x => stacksOn(s.file, `${x.inv}:${x.idx}`) ? x.maxStacks : x.max;', money)
        self.assertIn('const left = items.filter(x => shown(x) < lim(x)).length;', money)

    def test_click_handler_fills_every_money_input_to_its_own_max(self):
        self.assertIn("if (a === 'mg3-money-all') {", JS)
        handler = between("if (a === 'mg3-money-all') {", "if (a === 'reload') {")
        self.assertIn('$$(\'input[data-edit="money"]\')', handler)
        self.assertIn("input.getAttribute('max')", handler)
        self.assertIn('onEdit(input)', handler)
        self.assertIn('renderMain()', handler)

    def test_every_new_text_in_every_language(self):
        self.assertEqual(len(LANGS), 15)
        for text in NEW:
            for code, d in LANGS.items():
                self.assertTrue(d.get(text), f'{code}: {text}')
                self.assertNotIn('—', d[text])
                self.assertEqual(sorted(re.findall(r'\{\d\}', text)), sorted(re.findall(r'\{\d\}', d[text])), f'{code}: {text}')


if __name__ == '__main__':
    unittest.main()
