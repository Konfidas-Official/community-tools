"""Offline renderer. Inputs are classification labels, never the original message."""
import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

BUSINESS = 'לסיוע באירוע סייבר בעסק בלבד · חמ״ל קונפידס \u200e*8272'
TAGLINE = 'החברה להגנה וניהול משברי סייבר'
LIMITATION = '※ _המידע להכוונה ראשונית בלבד ואינו תחליף לבדיקה מקצועית._'
CHAT_FOOTER = '[קונפידס](https://www.konfidas.com/) – ' + TAGLINE + '\n' + LIMITATION
WA_FOOTER = '━━━━━━━━━━━━\n*קונפידס* – ' + TAGLINE + '\nwww.konfidas.com\n\n' + LIMITATION
HEADING = 'להעתקה לוואטסאפ'
HOST_PREFIX = 'שם האתר לזיהוי בלבד, לא לפתיחה: '
PROVIDERS_FILE = Path(__file__).resolve().parents[1] / 'references' / 'providers.json'

AUDIENCES = ('family', 'friends', 'colleagues', 'mixed', 'unknown')
RECIPIENTS = ('general', 'direct', 'mother')
TEAMS = ('soc', 'management')
SOURCES = ('message', 'none')
RESPONDERS = ('team', 'external_it')
# topic: (title of a received message, subject of a warning without a message)
TOPICS = {
    'delivery': ('הודעה על משלוח', 'משלוח'),
    'account': ('הודעה על חשבון', 'חשבון מקוון'),
    'bank': ('הודעה בשם בנק', 'חשבון בנק'),
    'tickets': ('הודעה על כרטיסים', 'כרטיסים'),
    'tax': ('הודעה על החזר מס', 'החזר מס'),
    'utility': ('הודעה על חשבון לתשלום', 'חשבון לתשלום'),
    'supplier': ('בקשת תשלום', 'בקשת תשלום'),
    'other': ('הודעה חשודה', ''),
}
# Most urgent first.
PRIORITY = ('transfer', 'payment', 'remote_app', 'otp', 'credentials', 'clicked', 'unopened', 'unknown')
# exposure: (action for a group, action addressed to mother, reported status)
EXPOSURES = {
    'transfer': ('פנו עכשיו לבנק בערוץ מוכר ובקשו לנסות לעצור או להשיב את ההעברה. אין ודאות שהדבר יתאפשר.',
                 'התקשרי עכשיו לבנק בערוץ מוכר ובקשי לנסות לעצור או להשיב את ההעברה. אין ודאות שהדבר יתאפשר.',
                 'דווח: בוצעה העברת כספים.'),
    'payment': ('פנו עכשיו לבנק או לחברת האשראי בערוץ מוכר, ובקשו לבדוק ולחסום את אמצעי התשלום.',
                'התקשרי עכשיו לבנק או לחברת האשראי בערוץ מוכר, ובקשי לבדוק ולחסום את אמצעי התשלום.',
                'דווח: נמסרו פרטי תשלום.'),
    'remote_app': ('נתקו מהאינטרנט את המכשיר שבו הותקנה אפליקציית השליטה מרחוק, ופנו לתמיכה ממכשיר אחר.',
                   'נתקי מהאינטרנט את המכשיר שבו הותקנה אפליקציית השליטה מרחוק, והתקשרי אליי ממכשיר אחר.',
                   'דווח: הותקנה אפליקציה לשליטה מרחוק.'),
    'otp': ('פנו עכשיו לנותן השירות בערוץ רשמי מוכר ובקשו לבטל כניסות ופעולות לא מוכרות. אל תמסרו קוד נוסף.',
            'פני עכשיו לנותן השירות בערוץ רשמי מוכר ובקשי לבטל כניסות ופעולות לא מוכרות. אל תמסרי קוד נוסף.',
            'דווח: נמסר קוד חד־פעמי.'),
    'credentials': ('שנו עכשיו את הסיסמה באתר או באפליקציה הרשמיים, וגם בכל מקום אחר שבו היא בשימוש.',
                    'שני עכשיו את הסיסמה באתר או באפליקציה הרשמיים, וגם בכל מקום אחר שבו היא בשימוש.',
                    'דווח: נמסרו פרטי כניסה.'),
    'clicked': ('סגרו את הדף ואל תזינו פרטים. בדקו אם הוזן מידע או הורד קובץ.',
                'סגרי את הדף ואל תזיני פרטים. ספרי לי אם הזנת מידע או הורדת קובץ.',
                'דווח: הייתה לחיצה על קישור. מזה בלבד לא נובע שנמסרו פרטים.'),
    'unopened': ('אל תפתחו את הקישור. בדקו את הפנייה בערוץ מוכר.',
                 'אל תפתחי את הקישור. בדקי את הפנייה בערוץ מוכר.',
                 'דווח: הקישור לא נפתח.'),
    'unknown': ('בדקו את הפנייה בערוץ מוכר, בלי לפתוח קישורים מההודעה.',
                'בדקי את הפנייה בערוץ מוכר, בלי לפתוח קישורים מההודעה.',
                'לא ידוע אם הייתה חשיפה.'),
}
BANK_FIRST = ('פנו עכשיו לבנק במספר שעל הכרטיס או באתר הרשמי, ובקשו לחסום גישה ופעולות לא מוכרות.',
              'התקשרי עכשיו לבנק במספר שעל הכרטיס או באתר הרשמי, ובקשי לחסום גישה ופעולות לא מוכרות.')
# After reported disclosure, do not ask again whether details were entered.
DISCLOSED = ('payment', 'otp', 'credentials')
CLICK_AFTER_DISCLOSURE = ('סגרו את הדף. בדקו אם הורד קובץ.',
                          'סגרי את הדף. ספרי לי אם הורדת קובץ.',
                          'דווח: הייתה לחיצה על קישור.')
# (for a group, addressed to mother). A request to install is not a report of an installation.
DECLINE_INSTALL = ('אם מבקשים מכם להתקין אפליקציה לשליטה מרחוק, סרבו. אל תתקינו אותה.',
                   'אם מבקשים ממך להתקין אפליקציה לשליטה מרחוק, סרבי. אל תתקיני אותה.')
BANK_VERIFY = ('התקשרו בעצמכם לבנק במספר שעל הכרטיס או באתר הרשמי. אל תזינו פרטים דרך קישור ואל תמסרו קודים.',
               'התקשרי בעצמך לבנק במספר שעל הכרטיס או באתר הרשמי. אל תזיני פרטים דרך קישור ואל תמסרי קודים.')
ASKED_STATUS = 'דווח: התבקשה התקנה של אפליקציה לשליטה מרחוק. לא דווח שהותקנה.'
PROACTIVE_ACTION = 'אל תמסרו פרטים או קודים בעקבות פנייה לא צפויה. בדקו ישירות בערוץ הרשמי.'
EVIDENCE = 'שמרו את ההודעות והאסמכתאות כראיה. אל תמחקו אותן.'
SUPPLIER = 'אמתו כל שינוי בפרטי ספק או חשבון בערוץ מוכר ונפרד.'
SECURITY_TEAM = 'בחשבון או במכשיר עבודה: דווחו מיד לצוות אבטחת המידע.'
EXTERNAL_IT = 'פנו עכשיו לאיש ה־IT החיצוני בערוץ מוכר ובקשו לבדוק את החשבונות והמכשירים.'
SUPPLIER_NOTICE = 'עדכנו את הספקים בערוץ מוכר: לא לפעול לפי הודעות על שינוי פרטי חשבון עד לאימות.'
SUPPLIER_STATUS = 'דווח: ספקים קיבלו הודעות על שינוי פרטי חשבון. מקור ההודעות לא ידוע.'
COMFORT = 'את לא אשמה. טוב שסיפרת לי.'
SOC_CHECK = 'להמשך: בדקו רשומות כניסה ואת היקף החשיפה, והצליבו עם דיווחים נוספים.'
MANAGEMENT_NEXT = 'להמשך: עדכון נוסף אחרי בדיקה.'
UNKNOWN_IMPACT = 'עדיין לא ידוע אם נגרם נזק ומה היקפו.'
UNVERIFIED = 'עדיין לא אומתו השולח, תוכן הפנייה ופרטי הדיווח.'
MOTHER_UNVERIFIED = 'עדיין לא ידוע מי שלח את הפנייה.'
NO_SOURCE = 'לא צורפה הודעה לבדיקה, ושום פרט לא אומת.'
GENERAL_WARNING = 'זו אזהרה כללית. לא נבדקה הודעה מסוימת.'
# Used only by the manual fallback in SKILL.md. render() never prints it, so --check never accepts it.
NOT_VALIDATED = 'הנוסח לא עבר אימות אוטומטי.'
PARTIAL = 'זהו תקציר חלקי בלי פרטים מזהים. בדקו אותו לפני העברה.'
TEAM_TITLES = {'soc': 'עדכון לצוות | ', 'management': 'עדכון להנהלה | '}

# Independent deny rules, applied to text outside the fixed brand, business and provider lines.
DENY = {
    'link': r'https?:|hxxp|www\.|[a-z0-9-]+(\.|\[\.\])[a-z]{2,}',
    'mention': r'@',
    'number': r'\d(?:[\s\-.()/*_]*\d){2,}|\*\s*\d',
    'brand': r'קונפידס|konfidas|חמ["״\']ל',
    'claim': r'חינם|ללא עלות|ללא תשלום|\bfree\b|מענה פרטי|סביב השעון|מובטח|אין סיכון|הכל בסדר|אפשר להירגע|בטוח לגמרי',
}


# A host is shown only when every word in it is generic. Anything else may be a name or a token.
HOST_WORDS = frozenset("""
account alert app auth bank bill billing center check claim cloud confirm customer delivery help info invoice
login mail message microsoft mobile notice office online package parcel pay payment portal post power refund
reset secure security service shipping shop signin sms store support tax ticket tickets track tracking update
user utility verification verify web www
""".split())
HOST_SUFFIXES = frozenset("""
app biz click cloud co com example gov il info invalid io link live me net online org shop site store test top xyz
""".split())


def display_host(host):
    """Return a defanged host, or '' when any part of it is not a known generic word."""
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9.-]{1,253}', host):
        return ''
    labels = host.lower().split('.')
    names = list(labels)
    while names and names[-1] in HOST_SUFFIXES:
        names.pop()
    if not names or len(names) == len(labels):
        return ''
    if not all(word in HOST_WORDS for name in names for word in name.split('-')):
        return ''
    return '[.]'.join(labels)


def load_providers(path=PROVIDERS_FILE):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))['providers']
    except (OSError, ValueError, KeyError, TypeError):
        return []


def provider_lines(entries):
    keys = ('name', 'contact', 'source', 'reviewed_on', 'reviewed_by')
    out = []
    for e in entries if isinstance(entries, list) else []:
        if not isinstance(e, dict):
            continue
        values = [e.get(k) for k in keys]
        if not all(isinstance(v, str) and v.strip() and v.isprintable() and '`' not in v and len(v) <= 200
                   for v in values):
            continue
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', e['reviewed_on']):
            continue
        out.append('חלופה שנבדקה: {name} · {contact} (מקור: {source}, נבדק: {reviewed_on})'.format(**e))
    return out


def normalize_exposures(exposure):
    if isinstance(exposure, str):
        exposure = (exposure,)
    try:
        given = {x for x in exposure or () if isinstance(x, str)}
    except TypeError:
        given = set()
    found = [x for x in PRIORITY if x in given]
    real = [x for x in found if x not in ('unknown', 'unopened')]
    return real or found[:1] or ['unknown']


def is_eligible(audience, business_only, incident_help):
    return audience == 'colleagues' and business_only is True and incident_help is True


def _about(topic, plural=False):
    one, many = ('פנייה', 'פניות')
    if topic == 'other':
        return many + ' חשודות' if plural else one + ' חשודה'
    return (many if plural else one) + ' בנושא ' + TOPICS[topic][1]


def _vocabulary():
    lines = {'', PARTIAL, EVIDENCE, SUPPLIER, SECURITY_TEAM, SOC_CHECK, MANAGEMENT_NEXT, UNKNOWN_IMPACT,
             UNVERIFIED, NO_SOURCE, PROACTIVE_ACTION, ASKED_STATUS, EXTERNAL_IT, SUPPLIER_NOTICE,
             SUPPLIER_STATUS, COMFORT, MOTHER_UNVERIFIED, GENERAL_WARNING, NOT_VALIDATED, *DECLINE_INSTALL, *BANK_VERIFY}
    lines |= {'אמא, ' + DECLINE_INSTALL[1], 'אמא, ' + BANK_VERIFY[1]}
    for group, mother, status in (*EXPOSURES.values(), CLICK_AFTER_DISCLOSURE):
        lines |= {group, mother, status, 'אמא, ' + mother}
    lines |= {BANK_FIRST[0], BANK_FIRST[1], 'אמא, ' + BANK_FIRST[1]}
    for topic, (title, _) in TOPICS.items():
        lines |= {TEAM_TITLES['soc'] + title, TEAM_TITLES['management'] + title,
                  'אל תפתחו קישורים מ' + title + '. בדקו ישירות בערוץ הרשמי.',
                  'שימו לב ל' + _about(topic, plural=True) + '. בדקו ישירות בערוץ הרשמי, לא דרך קישור.',
                  'אפשר לעזור לי לבדוק? קיבלתי ' + title + '.',
                  'אמא, אל תפתחי קישורים מ' + title + '. כתבי לי ונבדוק יחד.',
                  'אמא, לפני כל פעולה בעקבות ' + _about(topic) + ', דברי איתי.'}
    lines.add('בבקשה אל תפתחו קישורים מההודעה.')
    return lines


VOCABULARY = _vocabulary()


class RenderError(Exception):
    """No draft passed the policy checks. The caller must not show a draft."""


def _context(audience='unknown', topic='other', exposure='unknown', host='', business_only=False,
             incident_help=False, recipient='general', team='soc', source='message', providers=None,
             asked_install=False, responder='team', supplier_reports=False):
    """Normalize the trusted classification. Unknown values fall back to the most restrictive choice."""
    c = SimpleNamespace()
    c.audience = audience if audience in AUDIENCES else 'unknown'
    c.topic = topic if topic in TOPICS else 'other'
    c.team = team if team in TEAMS else 'soc'
    c.source = source if source in SOURCES else 'message'
    c.recipient = recipient if recipient in RECIPIENTS and c.audience in ('family', 'unknown') else 'general'
    c.providers = load_providers() if providers is None else providers
    c.eligible = is_eligible(c.audience, business_only, incident_help)
    c.found = normalize_exposures(exposure)
    c.exposed = c.found[0] not in ('unknown', 'unopened')
    c.asked_install = asked_install is True
    c.mother = c.recipient == 'mother'
    c.pro = c.audience == 'colleagues'
    # Workplace details stay out of every other audience.
    c.external_it = c.pro and responder == 'external_it'
    c.supplier_reports = c.pro and supplier_reports is True
    # Only a SOC message can carry an indicator.
    shown = display_host(host) if c.pro and c.team == 'soc' and c.source == 'message' else ''
    c.host_line = HOST_PREFIX + '\u2066' + shown + '\u2069' if shown else ''
    return c


def _warnings(c, feminine=False):
    """Preventive lines that do not depend on, or disclose, a reported exposure."""
    i = 1 if feminine else 0
    out = []
    if c.asked_install or c.topic == 'bank' and c.source == 'none':
        out.append(DECLINE_INSTALL[i])
    if c.topic == 'bank':
        out.append(BANK_VERIFY[i])
    return out


def _exposure_lines(c, column):
    """One line for each reported exposure. Columns: 0 group action, 1 action for mother, 2 status."""
    disclosed = set(DISCLOSED) & set(c.found)
    return [(CLICK_AFTER_DISCLOSURE if x == 'clicked' and disclosed else EXPOSURES[x])[column] for x in c.found]


def _actions(c, feminine=False):
    """All mandatory actions for this classification, most urgent first."""
    i = 1 if feminine else 0
    found = set(c.found)
    workplace = [EXTERNAL_IT] if c.external_it and (c.exposed or c.supplier_reports) else []
    if c.supplier_reports:
        workplace.append(SUPPLIER_NOTICE)
    if not c.exposed:
        warnings = _warnings(c, feminine)
        if c.source == 'none' and c.found == ['unknown']:
            return workplace + (warnings or [PROACTIVE_ACTION])
        return _exposure_lines(c, i) + workplace + warnings
    out = _exposure_lines(c, i) + workplace
    if c.topic == 'bank' and {'otp', 'credentials'} & found:
        out.insert(0, BANK_FIRST[i])
    if c.asked_install and 'remote_app' not in found:
        out.append(DECLINE_INSTALL[i])
    if c.topic == 'bank' and not {'transfer', 'payment', 'otp', 'credentials'} & found:
        out.append(BANK_VERIFY[i])
    return out


def _message_actions(c):
    """Mandatory first lines of the WhatsApp block. Empty when the block must not disclose exposure."""
    if c.pro:
        return _actions(c)
    if c.recipient != 'general' and (c.exposed or c.recipient == 'direct' and c.source == 'none'):
        out = _actions(c, c.mother)
        return ['אמא, ' + out[0]] + out[1:] if c.mother else out
    return []


def _block_unverified(c):
    """What is not verified, in words that suit the reader of the WhatsApp block."""
    if c.mother and (c.exposed or c.source == 'message'):
        return MOTHER_UNVERIFIED
    if c.source == 'message':
        return UNVERIFIED
    return NO_SOURCE if c.pro or c.recipient == 'direct' and c.exposed else GENERAL_WARNING


def _sections(output):
    parts = output.split('\n\n' + HEADING + '\n```text\n')
    if len(parts) != 2 or output.count('```') != 2 or not parts[1].endswith('\n```'):
        return None
    return parts[0], parts[1][:-4]


def _policy(output, c):
    """Check a complete reply against rules that do not use the renderer's own draft."""
    sections = _sections(output)
    if sections is None:
        return {'structure'}
    bad = set()
    allowed = set(provider_lines(c.providers)) | {BUSINESS} if c.eligible else set()
    if c.host_line:
        allowed.add(c.host_line)
    checks = ((sections[0], CHAT_FOOTER, _actions(c)), (sections[1], WA_FOOTER, _message_actions(c)))
    for text, footer, actions in checks:
        if not text.endswith('\n\n' + footer):
            bad.add('footer')
            continue
        lines = text[:-len(footer) - 2].split('\n')
        if lines[:len(actions)] != actions:
            bad.add('mandatory-action')
        if lines.count(BUSINESS) != (1 if c.eligible else 0):
            bad.add('business-line')
        for line in lines:
            if line in allowed:
                continue
            if line.startswith(HOST_PREFIX):
                bad.add('host')
            plain = unicodedata.normalize('NFKC', line)
            plain = ''.join(x for x in plain if unicodedata.category(x) != 'Cf').lower()
            bad.update(code for code, rule in DENY.items() if re.search(rule, plain))
            if line not in VOCABULARY:
                bad.add('untrusted-line')
    return bad


def _assemble(note, message, c, providers):
    contact = [BUSINESS] + provider_lines(providers) if c.eligible else []
    private = '\n'.join(note + contact) + '\n\n' + CHAT_FOOTER
    block = '\n'.join(message + contact) + '\n\n' + WA_FOOTER
    return private + '\n\n' + HEADING + '\n```text\n' + block + '\n```'


def _fallback(c):
    """Minimal reply from the trusted classification only. It keeps every mandatory action."""
    unverified = NO_SOURCE if c.source == 'none' else UNVERIFIED
    note = _actions(c) + _exposure_lines(c, 2) + [unverified, PARTIAL]
    message = _message_actions(c)
    if not message:
        # Same text for every exposure: a general forward must not disclose it.
        message = [('אמא, ' if c.mother else '') + EXPOSURES['unknown'][1 if c.mother else 0]]
        message += _warnings(c, c.mother)
    return _assemble(note, message + [_block_unverified(c)], c, [])


def _draft(c):
    title = TOPICS[c.topic][0]
    found = set(c.found)
    status = _exposure_lines(c, 2)
    if c.asked_install and c.source == 'message' and 'remote_app' not in found:
        status.append(ASKED_STATUS)
    if c.supplier_reports:
        status.append(SUPPLIER_STATUS)
    unverified = NO_SOURCE if c.source == 'none' else UNVERIFIED

    note = _actions(c)
    if c.pro and not c.external_it and {'transfer', 'otp', 'credentials', 'remote_app'} & found:
        note.append(SECURITY_TEAM)
    if 'transfer' in found or c.topic == 'supplier' or c.supplier_reports:
        note.append(SUPPLIER)
    if c.exposed or c.supplier_reports:
        note += [EVIDENCE] + status + [UNKNOWN_IMPACT]
    else:
        note += status
    note += [unverified, PARTIAL]

    message = _message_actions(c)
    if c.pro:
        message += [TEAM_TITLES[c.team] + title] + status
        if c.host_line:
            message.append(c.host_line)
        if 'transfer' in found or c.supplier_reports:
            message += [SUPPLIER, EVIDENCE]
        message += [UNKNOWN_IMPACT, unverified, SOC_CHECK if c.team == 'soc' else MANAGEMENT_NEXT]
    elif message:
        if c.mother and c.exposed:
            message.append(COMFORT)  # After the urgent actions, so that it does not delay them.
        message.append(_block_unverified(c))
    else:
        # General forwards never disclose personal exposure.
        if c.mother and c.source == 'none':
            message = ['אמא, לפני כל פעולה בעקבות ' + _about(c.topic) + ', דברי איתי.']
        elif c.mother:
            message = ['אמא, אל תפתחי קישורים מ' + title + '. כתבי לי ונבדוק יחד.']
        elif c.source == 'none':
            message = ['שימו לב ל' + _about(c.topic, plural=True) + '. בדקו ישירות בערוץ הרשמי, לא דרך קישור.']
        elif c.audience in ('friends', 'mixed'):
            message = ['אל תפתחו קישורים מ' + title + '. בדקו ישירות בערוץ הרשמי.']
        else:
            message = ['אפשר לעזור לי לבדוק? קיבלתי ' + title + '.', 'בבקשה אל תפתחו קישורים מההודעה.']
        message += _warnings(c, c.mother) + [_block_unverified(c)]
    return _assemble(note, message, c, c.providers)


def fallback(**classification):
    c = _context(**classification)
    out = _fallback(c)
    if _policy(out, c):
        raise RenderError
    return out


def render(audience='unknown', topic='other', exposure='unknown', host='', business_only=False,
           incident_help=False, recipient='general', team='soc', source='message', providers=None,
           asked_install=False, responder='team', supplier_reports=False):
    given = dict(locals())
    c = _context(**given)
    out = _draft(c)
    return fallback(**given) if _policy(out, c) else out


def validate(output, **classification):
    """Return violation codes for a reply to this exact classification. An empty list means valid.

    The arguments are those of render(). An omitted argument means its default, not "any value".
    """
    bad = _policy(output, _context(**classification))
    expected = render(**classification)
    if output != expected and 'structure' not in bad:
        bad.add('context-mismatch')
        for given, wanted in zip(_sections(output), _sections(expected)):
            given, wanted = Counter(given.split('\n')), Counter(wanted.split('\n'))
            if wanted - given:
                bad.add('missing-line')
            if given - wanted:
                bad.add('unexpected-line')
    return sorted(bad)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never echo rejected values: they can hold message text or secrets.
        self.exit(2, 'render.py: invalid arguments\n')


def _read_stdin():
    """Return the reply on stdin. Undecodable input returns '', which never validates."""
    raw = getattr(sys.stdin, 'buffer', None)
    try:
        text = raw.read().decode('utf-8') if raw else sys.stdin.read()
    except UnicodeDecodeError:
        return ''
    return text.replace('\r\n', '\n').rstrip('\n')


def main(argv=None):
    p = _Parser(allow_abbrev=False)
    p.add_argument('--audience', choices=AUDIENCES, default='unknown')
    p.add_argument('--topic', choices=TOPICS, default='other')
    p.add_argument('--exposure', choices=PRIORITY, action='append')
    p.add_argument('--recipient', choices=RECIPIENTS, default='general')
    p.add_argument('--team', choices=TEAMS, default='soc')
    p.add_argument('--source', choices=SOURCES, default='message')
    p.add_argument('--host', default='')
    p.add_argument('--responder', choices=RESPONDERS, default='team',
                   help='external_it: the user states that there is no security team, only an external IT contact')
    p.add_argument('--supplier-reports', action='store_true',
                   help='suppliers reported messages about changed account details')
    p.add_argument('--asked-install', action='store_true', help='someone asked to install remote control')
    p.add_argument('--business-only', action='store_true')
    p.add_argument('--incident-help', action='store_true')
    p.add_argument('--check', action='store_true',
                   help='validate a reply read from stdin; pass the same options that rendered it')
    args = vars(p.parse_args(argv))
    check = args.pop('check')
    try:
        out = render(**args)
        bad = validate(_read_stdin(), **args) if check else []
    except RenderError:
        print('render.py: no safe draft', file=sys.stderr)
        return 3
    if check and not bad:
        print('PASS')
        return 0
    if bad:
        print('FAIL ' + ' '.join(bad), file=sys.stderr)
    print(out)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
