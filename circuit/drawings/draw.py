"""Draw the annotated circuit diagrams from the board specs.

usage: python3 circuit/drawings/draw.py [--check]

Every part label is looked up in the spec, so a changed value or a removed part changes or breaks
the drawing. Exit 1 = a committed drawing is stale.
"""
import importlib.util
import json
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'doc/public/img/circuit'
SPEC = ROOT / 'hardware/board-l/scripts/schgen/board_l_spec.py'
P15 = json.loads((Path(__file__).parent / 'p15-parts.json').read_text())

INK, WIRE, POWER, MUTED, NOTE = '#1f2937', '#334155', '#b45309', '#64748b', '#1d4ed8'


def board_l():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('board_l_spec', SPEC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    values = {ref: part[1] for ref, part in module.COMPONENTS.items()}
    return values, module.NETS


class Drawing:
    def __init__(self, title, desc, width, height, values, nets):
        self.values, self.used = values, set()
        self.pin_net = {pin: net for net, pins in nets.items() for pin in pins}
        self.head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
                     f'height="{height}" role="img" aria-labelledby="t d" font-family="system-ui, sans-serif" font-size="13">'
                     f'<title id="t">{escape(title)}</title><desc id="d">{escape(desc)}</desc>'
                     f'<rect width="{width}" height="{height}" fill="#ffffff"/>')
        self.body = []

    def wire(self, *points, net=None, power=False):
        path = ' '.join(f'{x},{y}' for x, y in points)
        self.body.append(f'<polyline points="{path}" fill="none" stroke="{POWER if power else WIRE}" '
                         f'stroke-width="{2.5 if power else 1.5}"/>')

    def text(self, x, y, text, anchor='start', size=13, fill=INK, weight=400):
        self.body.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" fill="{fill}" '
                         f'font-weight="{weight}">{escape(text)}</text>')

    def dot(self, x, y):
        self.body.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{INK}"/>')

    def value(self, ref):
        self.used.add(ref)
        return self.values[ref]

    def joins(self, *pins):
        """The pins drawn as connected must share one net in the spec."""
        nets = {self.pin_net.get(pin) for pin in pins}
        if len(nets) != 1 or None in nets:
            raise SystemExit(f'{pins} are not one net: {nets}')
        return nets.pop()

    def across(self, x, y, ref, value=None, kind='res', below=False):
        """A two-pin part on a horizontal wire, 60 wide, centred on x."""
        value = value or self.value(ref)
        self.used.add(ref)
        self.symbol(x, y, kind, False)
        self.text(x, y + (30 if below else -30), ref, 'middle', weight=700)
        self.text(x, y + (45 if below else -15), value, 'middle', 12, MUTED)

    def down(self, x, y, ref, value=None, kind='cap', side=1, gnd=True):
        """A two-pin part hanging from (x, y), 60 tall, with ground below."""
        value = value or self.value(ref)
        self.used.add(ref)
        self.wire((x, y), (x, y + 12))
        self.symbol(x, y + 30, kind, True)
        self.wire((x, y + 48), (x, y + 60))
        anchor = 'start' if side > 0 else 'end'
        self.text(x + 15 * side, y + 27, ref, anchor, weight=700)
        self.text(x + 15 * side, y + 42, value, anchor, 12, MUTED)
        if gnd:
            self.ground(x, y + 60)

    def symbol(self, x, y, kind, vertical):
        turn = f' transform="rotate(90 {x} {y})"' if vertical else ''
        line = f'stroke="{INK}" stroke-width="1.8"'
        bg = f'<rect x="{x - 18}" y="{y - 8}" width="36" height="16" fill="#fff"/>'
        shape = {
            'res': f'<rect x="{x - 18}" y="{y - 7}" width="36" height="14" fill="#fff" {line}/>',
            'cap': f'{bg}<path d="M{x - 18} {y}H{x - 4}M{x + 4} {y}H{x + 18}M{x - 4} {y - 11}V{y + 11}M{x + 4} {y - 11}V{y + 11}" {line}/>',
            'coil': f'{bg}<path d="M{x - 18} {y}a4.5 5 0 0 1 9 0a4.5 5 0 0 1 9 0a4.5 5 0 0 1 9 0a4.5 5 0 0 1 9 0" fill="none" {line}/>',
            # Anode at the left or top end.
            'diode': f'{bg}<path d="M{x - 18} {y}H{x - 8}L{x - 8} {y - 9}L{x + 8} {y}L{x - 8} {y + 9}V{y}M{x + 8} {y - 9}V{y + 9}M{x + 8} {y}H{x + 18}" fill="none" {line}/>',
            # Cathode at the left or top end.
            'tvs': f'{bg}<path d="M{x + 18} {y}H{x + 8}L{x + 8} {y - 9}L{x - 8} {y}L{x + 8} {y + 9}V{y}M{x - 12} {y - 9}H{x - 8}V{y + 9}H{x - 4}M{x - 8} {y}H{x - 18}" fill="none" {line}/>',
            'switch': f'{bg}<path d="M{x - 18} {y}H{x - 12}M{x + 12} {y}H{x + 18}M{x - 12} {y}L{x + 11} {y - 10}" {line}/><circle cx="{x - 12}" cy="{y}" r="2.5" fill="{INK}"/><circle cx="{x + 12}" cy="{y}" r="2.5" fill="{INK}"/>',
        }[kind]
        self.body.append(f'<g{turn}>{shape}</g>')

    def ground(self, x, y):
        self.body.append(f'<path d="M{x} {y}V{y + 5}M{x - 10} {y + 5}H{x + 10}M{x - 6} {y + 9}H{x + 6}M{x - 2} {y + 13}H{x + 2}" '
                         f'stroke="{INK}" stroke-width="1.8" fill="none"/>')

    def box(self, x, y, w, h, title, sub='', fill='#f1f5f9'):
        self.body.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="{fill}" stroke="{INK}" stroke-width="1.8"/>')
        self.text(x + w / 2, y + 20, title, 'middle', 14, weight=700)
        if sub:
            self.text(x + w / 2, y + 36, sub, 'middle', 12, MUTED)

    def pin(self, x, y, name, number, side):
        """A pin on a box edge. side: -1 left, 1 right."""
        self.text(x - 6 * side, y + 4, name, 'end' if side > 0 else 'start', 12)
        self.text(x + 5 * side, y - 4, number, 'start' if side > 0 else 'end', 10, MUTED)

    def tag(self, x, y, net, side=1):
        width = 8 * len(net) + 14
        left = x if side > 0 else x - width
        self.body.append(f'<rect x="{left}" y="{y - 10}" width="{width}" height="20" rx="3" fill="#ecfdf5" stroke="#047857"/>')
        self.text(left + width / 2, y + 4, net, 'middle', 12, '#065f46', 600)

    def note(self, x, y, number, lines):
        self.body.append(f'<circle cx="{x}" cy="{y}" r="10" fill="{NOTE}"/>')
        self.text(x, y + 4.5, str(number), 'middle', 12, '#ffffff', 700)
        for i, line in enumerate(lines):
            self.text(x + 16, y + 4 + 16 * i, line, 'start', 12, NOTE)

    def block(self, x, y, w, title, sub, fill='#f1f5f9'):
        """A flow block 52 tall, centred on x."""
        self.body.append(f'<rect x="{x - w / 2}" y="{y}" width="{w}" height="52" rx="6" fill="{fill}" stroke="{INK}" stroke-width="1.5"/>')
        self.text(x, y + 22, title, 'middle', 14, weight=700)
        self.text(x, y + 41, sub, 'middle', 12, MUTED)

    def arrow(self, *points, label='', power=False, at=None, anchor='start'):
        self.wire(*points, power=power)
        (px, py), (x, y) = points[-2:]
        colour = POWER if power else WIRE
        head = f'M{x} {y}l-5 {-9 if y > py else 9}h10z' if x == px else f'M{x} {y}l{-9 if x > px else 9} -5v10z'
        self.body.append(f'<path d="{head}" fill="{colour}"/>')
        if label:
            lx, ly = at or (x + 8, (py + y) / 2 + 3)
            self.text(lx, ly, label, anchor, 12, colour)

    def svg(self):
        return self.head + '\n' + '\n'.join(self.body) + '\n</svg>\n'


def overview(values, nets):
    d = Drawing('Machiya の構成', 'USB-C 電源から P15、Board L を通って LED が光るまでの流れ。つまみと温度センサーはマイコンが読む。',
                560, 560, values, nets)
    soft = '#fff7ed'
    d.block(280, 16, 220, 'USB-C PD 電源', '15 V を出せるもの')
    d.arrow((280, 68), (280, 104), power=True)
    d.block(280, 104, 260, 'P15', '15 V を要求して受ける。変更しない', soft)
    d.joins('J2.1', 'F1.1')
    d.arrow((280, 156), (280, 204), power=True, label='15 V、ATT、PDOK')
    d.body.append('<rect x="12" y="188" width="536" height="360" rx="8" fill="none" stroke="#94a3b8" stroke-dasharray="6 4"/>')
    d.text(24, 208, 'Board L', weight=700, fill=MUTED)
    d.block(280, 204, 230, 'F1 と SW2', '過電流への備えと電源スイッチ')
    d.arrow((280, 256), (280, 278), (140, 278), (140, 302), power=True)
    d.arrow((280, 256), (280, 278), (420, 278), (420, 302), power=True)
    d.block(140, 302, 220, 'U2 ' + d.value('U2'), 'LED を定電流で駆動')
    d.block(420, 302, 220, 'U4 ' + d.value('U4'), '3.3 V を作る')
    d.joins('U4.1', 'U3.4')
    d.arrow((470, 354), (470, 392), power=True, label='3.3 V')
    d.block(420, 392, 220, 'U3 ' + d.value('U3'), '明るさを決める')
    d.joins('U2.4', 'R20.2')
    d.arrow((310, 418), (215, 418), (215, 354))
    d.text(222, 374, 'CTRL (直流)', size=12, fill=WIRE)
    d.arrow((90, 354), (90, 484), power=True)
    d.block(110, 484, 176, 'LED 24 個', '3 個直列 × 8 列')
    d.block(310, 484, 160, 'RV1 つまみ', '明るさ')
    d.block(470, 484, 140, 'RT1 温度', 'LED の近く')
    for x in (360, 480):
        d.arrow((x, 484), (x, 444))
    return d


def power_tree(values, nets):
    d = Drawing('電源ツリー', 'USB-C の VBUS が保護部品とスイッチを通り、LED 駆動と 3.3 V に分かれる順番。', 560, 640, values, nets)
    soft = '#fff7ed'
    rows = ((16, 'J1 USB-C', '5 V で始まり、契約後に 15 V', soft), (104, 'D5 ' + P15['parts']['D5'] + ' と C1', '入力のサージを吸収', soft),
            (192, 'Q1 ' + P15['parts']['Q1'], '15 V 契約の後に ON', soft), (280, 'F1 PPTC', '保持 750 mA、定格 30 V', '#f1f5f9'),
            (368, 'SW2 電源スイッチ', 'OFF で下の 2 つを切る', '#f1f5f9'), (456, 'D10 ' + values['D10'], '15 V のサージを吸収', '#f1f5f9'))
    d.joins('J2.1', 'F1.1'); d.joins('F1.2', 'SW2.2'); d.joins('SW2.1', 'D10.1', 'U2.8', 'U4.3')
    labels = ('VBUS_IN', 'VBUS_IN', 'VBUS_OUT (P15) = VBUS_L (Board L)', 'V15_FUSED', 'V15')
    for i, (y, title, sub, fill) in enumerate(rows):
        d.block(280, y, 270, title, sub, fill)
        if i:
            d.arrow((280, y - 36), (280, y), power=True, label=labels[i - 1])
    d.arrow((280, 508), (280, 530), (140, 530), (140, 556), power=True)
    d.arrow((280, 508), (280, 530), (420, 530), (420, 556), power=True)
    d.block(140, 556, 250, 'U2 ' + values['U2'], '名目の全開で平均 500 mA')
    d.block(420, 556, 250, 'U4 ' + values['U4'], '3.3 V: U3、RV1、RT1 へ')
    d.text(280, 630, '橙の枠は P15、灰の枠は Board L', 'middle', 12, MUTED)
    return d


def power_input():
    d = Drawing('P15 の電源入力', 'USB-C の VBUS を Q1 で切り替え、15 V 契約の後に JOUT1 へ出す回路。U1 が契約と切替を制御する。',
                1160, 660, P15['parts'], P15['nets'])
    y = 110
    d.box(20, 60, 90, 240, 'J1', 'USB-C')
    for name, number, at in (('VBUS', '2, 5', y), ('CC1', '3', 210), ('CC2', '4', 240), ('GND', '1, 6', 275)):
        d.pin(110, at, name, number, 1)
    d.wire((110, 275), (126, 275)); d.ground(126, 275)
    d.wire((110, y), (720, y), power=True)
    d.tag(150, y - 32, d.joins('J1.2', 'C1.2', 'D5.1', 'R29.1', 'R11.2', 'Q1.2', 'C35.2', 'R14.1'))
    d.dot(200, y); d.down(200, y, 'C1')
    d.dot(300, y); d.down(300, y, 'D5', kind='tvs')
    d.box(720, 80, 90, 62, 'Q1', d.value('Q1'))
    d.pin(720, y, '', 'S', -1); d.pin(810, y, '', 'D', 1)
    d.wire((810, y), (1050, y), power=True)
    d.tag(850, y - 32, d.joins('Q1.3', 'JOUT1.1', 'JOUT1.2', 'R13.1'))
    d.box(1050, 60, 90, 240, 'JOUT1', 'Board L へ')
    for name, number, at in (('15 V', '1, 2', y), ('ATT', '3', 190), ('PDOK', '4', 220), ('GND', '5, 6', 275)):
        d.pin(1050, at, name, number, -1)
    d.wire((1050, 275), (1020, 275)); d.ground(1020, 275)
    # Gate network
    gate = 210
    d.joins('Q1.1', 'R11.1', 'R12.2', 'C35.1')
    d.wire((765, 142), (765, gate), (575, gate))
    d.text(772, 160, 'G', size=10, fill=MUTED)
    d.dot(575, y); d.wire((575, y), (575, 130)); d.down(575, 130, 'R11', kind='res', side=-1, gnd=False); d.wire((575, 190), (575, gate))
    d.dot(650, y); d.wire((650, y), (650, 130)); d.down(650, 130, 'C35', gnd=False); d.wire((650, 190), (650, gate)); d.dot(650, gate)
    d.dot(700, gate); d.wire((700, gate), (700, 240)); d.down(700, 240, 'R12', kind='res', gnd=False)
    d.wire((700, 300), (700, 350), (640, 350)); d.joins('U1.16', 'R12.1')
    # Controller
    d.box(400, 290, 240, 290, 'U1', 'STUSB4500QTR')
    for name, number, at in (('CC1', '2', 350), ('CC2', '4', 380), ('VDD', '24', 420), ('SCL', '7', 470), ('SDA', '8', 500), ('RESET', '6', 545)):
        d.pin(400, at, name, number, -1)
    for name, number, at in (('VBUS_EN_SNK', '16', 350), ('ATT', '11', 390), ('PDOK', '20', 420), ('DISCH', '9', 460), ('VREG_1V2', '21', 500), ('VREG_2V7', '23', 540)):
        d.pin(640, at, name, number, 1)
    d.joins('J1.3', 'U1.2'); d.joins('J1.4', 'U1.4')
    d.wire((110, 210), (160, 210), (160, 350), (400, 350)); d.wire((110, 240), (145, 240), (145, 380), (400, 380))
    d.tag(170, 334, 'CC1'); d.tag(170, 396, 'CC2')
    # Local supply, drawn in the row between the bus and the controller
    d.dot(410, y); d.wire((410, y), (410, 175))
    d.down(410, 175, 'R29', kind='res', gnd=False)
    d.wire((410, 235), (410, 262), (360, 262)); d.across(330, 262, 'R30', below=False)
    d.wire((360, 262), (348, 262)); d.wire((312, 262), (250, 262), (250, 420), (400, 420))
    d.joins('R30.2', 'U1.24', 'D9.1', 'C2.2', 'C38.1')
    d.tag(262, 440, 'VDD_LOC')
    # SCL and SDA
    d.wire((400, 470), (110, 470)); d.wire((400, 500), (110, 500))
    d.box(20, 415, 90, 115, 'J2', '書込み用'); d.pin(110, 470, 'SCL', '1', 1); d.pin(110, 500, 'SDA', '2', 1)
    d.text(130, 520, 'R22、R23: ' + d.value('R22') + ' で GND へ', size=12, fill=MUTED); d.used.add('R23')
    d.wire((400, 545), (360, 545)); d.across(342, 545, 'R21', below=True); d.wire((324, 545), (300, 545)); d.ground(300, 545)
    d.joins('U1.6', 'R21.1')
    # Outputs
    d.joins('U1.11', 'JOUT1.3'); d.joins('U1.20', 'JOUT1.4')
    d.wire((640, 390), (980, 390), (980, 190), (1050, 190)); d.wire((640, 420), (1000, 420), (1000, 220), (1050, 220))
    d.wire((640, 460), (900, 460), (900, 300)); d.joins('U1.9', 'R13.2')
    d.dot(900, y); d.wire((900, y), (900, 240)); d.down(900, 240, 'R13', kind='res', gnd=False)
    d.wire((640, 500), (780, 500)); d.down(780, 500, 'C34'); d.wire((640, 540), (690, 540)); d.down(690, 540, 'C30')
    d.note(660, 40, 1, ['15 V 契約の後だけ出力する設定。個体ごとの書込みと確認は NOT RUN'])
    d.note(250, 40, 2, ['D5 は 16 V の保護。20 V 契約には使えない'])
    d.note(860, 540, 3, ['VDD_LOC には D9、C2、C38 がつながる:',
                         f'D9 {d.value("D9")}、C2 {d.value("C2")}、', f'C38 {d.value("C38")}',
                         'R14 は VBUS_IN と U1 の 18 番の間',
                         'R19、R20 は CC の測定点につながる 0 Ω'])
    d.used.update(('R14', 'R19', 'R20')); d.joins('U1.18', 'R14.2')
    d.text(20, 645, '未実装: D6、D7、R17、R18。J3 は測定用パッド。', size=12, fill=MUTED)
    d.used.update(('D6', 'D7', 'R17', 'R18', 'J1', 'J2', 'J3', 'JOUT1', 'U1'))
    return d


def led_drive(values, nets):
    d = Drawing('Board L の LED 駆動', '15 V をヒューズとスイッチに通し、AL8860 で 8 列の LED を定電流駆動する回路。',
                1160, 620, values, nets)
    y = 100
    d.box(20, 60, 80, 170, 'J2', 'P15 から')
    d.pin(100, y + 15, '15 V', '1, 2', 1); d.pin(100, 200, 'GND', '5, 6', 1)
    d.wire((100, 200), (125, 200)); d.ground(125, 200)
    y = 115
    d.joins('J2.1', 'J2.2', 'F1.1'); d.joins('F1.2', 'SW2.2')
    d.wire((100, y), (1080, y), power=True)
    d.across(185, y, 'F1', 'PPTC 750 mA'); d.value('F1')
    d.across(300, y, 'SW2', 'ON / OFF', 'switch'); d.used.add('SW2')
    d.tag(380, y - 32, d.joins('SW2.1', 'D10.1', 'C10.1', 'C11.1', 'U2.8', 'RS1.1', 'D11.2', 'C12.1', 'C13.1'))
    for x, ref, kind in ((365, 'D10', 'tvs'), (460, 'C10', 'cap'), (555, 'C11', 'cap')):
        d.dot(x, y); d.down(x, y, ref, kind=kind)
    # Sense, inductor, strings
    d.dot(700, y); d.wire((700, y), (700, 135)); d.down(700, 135, 'RS1', kind='res', gnd=False)
    d.joins('RS1.2', 'L1.1', 'U2.1')
    d.wire((700, 195), (700, 225)); d.dot(700, 210); d.down(700, 225, 'L1', kind='coil', gnd=False)
    d.wire((700, 210), (640, 210), (640, 330)); 
    d.wire((700, 285), (700, 310), (1010, 310)); d.tag(712, 292, d.joins('L1.2', 'R30.1', 'R37.1'))
    for n, x in ((1, 780), (2, 880), (8, 1010)):
        first = 3 * n - 2
        d.joins(f'R{29 + n}.2', f'LED{first}.2'); d.joins(f'LED{first}.1', f'LED{first + 1}.2')
        if x < 1010:
            d.dot(x, 310)
        d.down(x, 310, f'R{29 + n}', '33 Ω 1 W', 'res', gnd=False)
        d.used.update(f'LED{first + k}' for k in range(3))
        for k in range(3):
            top = 370 + 44 * k
            d.wire((x, top), (x, top + 4)); d.symbol(x, top + 22, 'diode', True); d.wire((x, top + 40), (x, top + 44))
        d.text(x + 14, 440, f'LED{first}〜{first + 2}', size=12, fill=MUTED)
        d.wire((x, 502), (x, 530))
    d.value('R30')
    d.text(950, 520, '… 全 8 列 …', 'middle', 12, MUTED)
    d.used.update(f'R{29 + n}' for n in range(1, 9)); d.used.update(f'LED{n}' for n in range(1, 25))
    d.joins('LED3.1', 'LED24.1', 'U2.5', 'U2.6', 'D11.1')
    d.wire((1010, 530), (560, 530), (560, 500)); d.dot(780, 530); d.dot(880, 530)
    d.tag(640, 552, 'LED_N')
    d.dot(1080, y); d.dot(1010, 530); d.wire((1010, 530), (1100, 530), (1100, 330)); d.wire((1100, 270), (1100, y), (1080, y), power=False)
    d.symbol(1100, 300, 'tvs', True); d.wire((1100, 270), (1100, 282)); d.wire((1100, 318), (1100, 330))
    d.text(1086, 276, 'D11', 'end', weight=700); d.text(1086, 291, 'SS26', 'end', 12, MUTED); d.used.add('D11')
    # Driver
    d.box(440, 330, 220, 170, 'U2', 'AL8860MP-13'); d.used.add('U2')
    d.text(646, 326, '1', size=10, fill=MUTED); d.text(654, 346, 'SET', 'end', 12)
    d.pin(440, 390, 'VIN', '8', -1); d.pin(440, 440, 'CTRL', '4', -1)
    d.text(566, 516, '5, 6', size=10, fill=MUTED); d.text(560, 490, 'SW', 'middle', 12)
    d.text(490, 490, 'GND 2, 3, EP', 'middle', 11, MUTED)
    d.wire((440, 390), (405, 390)); d.tag(405, 390, 'V15', -1)
    d.wire((440, 440), (120, 440)); d.across(210, 440, 'R20'); d.joins('R20.2', 'U2.4', 'R21.1', 'C21.1', 'TP1.1')
    d.wire((192, 440), (120, 440)); d.tag(120, 440, d.joins('U3.13', 'R20.1'), -1)
    d.dot(275, 440); d.down(275, 440, 'R21', kind='res'); d.dot(350, 440); d.down(350, 440, 'C21', '100 nF'); d.value('C21')
    d.dot(315, 440); d.wire((315, 440), (315, 415)); d.text(315, 410, 'TP1', 'middle', 12, weight=700); d.used.add('TP1')
    d.note(150, 300, 1, ['電流を制限する部品は F1 だけ。', 'P15 側に電流制限はない'])
    d.note(730, 50, 2, ['0.1 V / 200 mΩ = 平均 500 mA (CTRL 全開時の名目値)'])
    d.note(30, 545, 3, ['20 kHz の PWM を直流に均す。上限 75.2 % はファームウェアだけの制限。'])
    d.note(30, 575, 4, ['CTRL は開放すると点灯側になる。リセット中は R21 が Low に保つ設計だが、TP1 の測定は NOT RUN。'])
    d.text(30, 608, f'C12 {d.value("C12")} と C13 {d.value("C13")} は U2 の VIN 直近に置く。', size=12, fill=MUTED)
    return d


def control(values, nets):
    d = Drawing('Board L の制御', '15 V から 3.3 V を作り、マイコンがつまみと温度を読んで PWM を出す回路。', 1160, 680, values, nets)
    y = 110
    d.wire((90, y), (300, y), power=True); d.tag(90, y, d.joins('U4.3', 'C14.1', 'SW2.1'), -1)
    d.dot(180, y); d.down(180, y, 'C14')
    d.box(300, 70, 190, 130, 'U4', 'AP63203WU-7'); d.used.add('U4')
    d.pin(300, y, 'VIN', '3', -1); d.pin(300, 165, 'EN', '2', -1); d.text(284, 185, '開放で自動起動', 'end', 12, MUTED)
    d.pin(490, y + 8, 'SW', '5', 1); d.pin(490, 160, 'BST', '6', 1); d.pin(490, 185, 'FB', '1', 1)
    d.wire((490, 118), (900, 118)); d.across(640, 118, 'L2', kind='coil'); d.joins('U4.5', 'L2.1', 'C15.1')
    d.dot(565, 118); d.wire((565, 118), (565, 160), (490, 160)); d.symbol(530, 160, 'cap', False)
    d.text(580, 150, 'C15', weight=700); d.text(580, 165, d.value('C15'), size=12, fill=MUTED)
    d.joins('L2.2', 'U4.1', 'C16.1', 'C17.1', 'U3.4')
    d.wire((490, 185), (690, 185), (690, 118)); d.dot(690, 118)
    d.tag(900, 118, 'V3P3')
    d.dot(750, 118); d.down(750, 118, 'C16'); d.dot(835, 118); d.down(835, 118, 'C17')
    d.box(430, 280, 260, 290, 'U3', 'STM32G031F8P6'); d.used.add('U3')
    for name, number, at in (('PA0 / ADC_IN0', '7', 370), ('PA4 / ADC_IN4', '11', 480), ('VDD', '4', 340)):
        d.pin(430, at, name, number, -1)
    d.text(560, 555, 'GND 5', 'middle', 11, MUTED)
    d.wire((430, 340), (400, 340)); d.tag(400, 340, 'V3P3', -1); d.used.update(('C18', 'C19'))
    # Knob
    d.wire((430, 370), (110, 370)); d.across(230, 370, 'R27')
    d.joins('R27.2', 'U3.7', 'R22.1', 'C22.1'); d.joins('RV1.2', 'R27.1')
    d.dot(290, 370); d.down(290, 370, 'R22', '100 kΩ', 'res'); d.value('R22'); d.dot(370, 370); d.down(370, 370, 'C22', '100 nF'); d.value('C22')
    d.box(20, 325, 90, 90, 'RV1', '10 kΩ'); d.used.add('RV1'); d.text(65, 380, '調光つまみ', 'middle', 12)
    d.text(65, 400, 'V3P3 と GND', 'middle', 11, MUTED)
    # NTC
    d.joins('U3.11', 'RT1.1', 'R26.2', 'C24.1')
    d.wire((430, 480), (400, 480), (400, 520), (120, 520))
    d.dot(120, 520); d.wire((120, 508), (120, 520)); d.symbol(120, 490, 'res', True); d.wire((120, 472), (120, 460)); d.tag(97, 450, 'V3P3')
    d.text(135, 487, 'R26', weight=700); d.text(135, 502, '100 kΩ', size=12, fill=MUTED); d.value('R26')
    d.down(120, 520, 'RT1', kind='res'); d.dot(260, 520); d.down(260, 520, 'C24', '100 nF'); d.value('C24')
    # Right side
    rows = (('PA6 / TIM3_CH1', '13', 340, 'U3.13'), ('PA5', '12', 380, 'U3.12'), ('PA7', '14', 420, 'U3.14'),
            ('PA13, PA14', '18, 19', 460, None), ('NRST', '6', 490, 'U3.6'), ('PA2, PA3', '9, 10', 530, None))
    for name, number, at, pin in rows:
        d.pin(690, at, name, number, 1)
    d.wire((690, 340), (760, 340)); d.tag(760, 340, d.joins('U3.13', 'R20.1')); d.text(850, 344, 'R20 を通して U2 の CTRL へ', size=12, fill=MUTED)
    d.wire((690, 380), (760, 380)); d.tag(760, 380, d.joins('U3.12', 'R24.2', 'J2.4')); d.text(820, 384, f'R24 {d.value("R24")} で V3P3 へ。J2 の 4 番', size=12, fill=MUTED)
    d.wire((690, 420), (760, 420)); d.tag(760, 420, d.joins('U3.14', 'R25.2', 'J2.3')); d.text(812, 424, f'R25 {d.value("R25")} で V3P3 へ。J2 の 3 番', size=12, fill=MUTED)
    d.joins('U3.18', 'J3.1'); d.joins('U3.19', 'J3.2'); d.joins('U3.6', 'J3.3', 'C20.1'); d.joins('U3.9', 'J4.1'); d.joins('U3.10', 'J4.2')
    d.wire((690, 460), (960, 460)); d.wire((690, 490), (960, 490)); d.wire((690, 530), (960, 530))
    d.box(960, 440, 170, 65, 'J3 (SWD)', '有無は要確認'); d.box(960, 512, 170, 45, 'J4 (UART パッド)')
    d.used.update(('J2', 'J3', 'J4', 'C20', 'R20'))
    d.note(960, 250, 1, ['PDOK と ATT は配線済み。', '現在のファームウェアは読まない'])
    d.note(30, 640, 2, ['RT1 は LED の間に置く。LED 温度との関係は未測定。'])
    d.note(560, 610, 3, ['書込みには V15 が必要。3.3 V は書込み器から供給しない。'])
    d.text(560, 650, f'U3 の近くに C18 {d.value("C18")}、C19 {d.value("C19")}、NRST に C20 {d.value("C20")}。', size=12, fill=MUTED)
    return d


def main():
    values, nets = board_l()
    led, logic = led_drive(values, nets), control(values, nets)
    supply = power_input()
    missing = set(values) - led.used - logic.used
    if missing:
        raise SystemExit(f'parts missing from the Board L drawings: {sorted(missing)}')
    if set(P15['parts']) != supply.used:
        raise SystemExit(f'P15 parts differ from the drawing: {sorted(set(P15["parts"]) ^ supply.used)}')
    stale = []
    for name, drawing in (('p15-power-input', supply), ('board-l-led-drive', led), ('board-l-control', logic),
                          ('overview', overview(values, nets)), ('power-tree', power_tree(values, nets))):
        path = OUT / f'{name}.svg'
        if '--check' in sys.argv:
            if not path.exists() or path.read_text() != drawing.svg():
                stale.append(path.name)
        else:
            path.write_text(drawing.svg())
    for name in stale:
        print(f'FAIL {name} is stale; run circuit/drawings/draw.py', file=sys.stderr)
    return 1 if stale else 0


if __name__ == '__main__':
    sys.exit(main())
