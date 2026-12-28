"""Words that never come up on a board by themselves: a live cloud leaves them out. Written turned by 13 letters, so that nobody
reads them by accident. The presenter can take out any other word."""
import codecs
import re

_LETTERS = str.maketrans("ıİğĞüÜşŞöÖçÇâêîôûñ@$0134", "iigguussooccaeiounasoiea")


def _read(words):
    return codecs.decode(words, "rot13").split()


# Whole words; beginnings that no decent word has; and words that are everyday ones of another language without their dots.
WHOLE = frozenset(_read(
    "nzvan nzvav nzvaqn nzx nzd fvx fvxv fvxvz fvxvzv fvxvzqr fvxr fvxrx fvxvx fvxrz fvxre fvxvf fvxgv nd bp bebfoh voar "
    "voaryre obx obxh obxgna xnucr xnucryre tning qnylnenx nff nffrf fuvg fuvgf fuvggl gvg gvgf pbpx pbpxf qvpx qvpxf snt phz encr juber fyhg "
    "cvff cbea cbeab nefpu nefpuybpu uher uhera sbgmr fpujnam zreqr pbaar pbaaneq chgr chgb chgnf chgnva cbyyn pnmmb zreqn "
    "fgebamb gebvn cbeen pnenyub yhy xhejn puhw cvmqn oylng fhxn uhv "))
STARTS = tuple(_read(
    "nzpvx nzpvt nzvanxb fvxgve fvxrlv fvxrev fvxrprz fvxrevz fvxvprz fvxvfzr fvxvfzrx lneenx lneent gnffnx gnfnx bebfch "
    "behfch crmrira tbgirera tbgyrx xnygnx xnygnt shpx zbgures ohyyfuvg ovgpu nffubyr phag avttre avttn chffl jnaxre "
    "qvyqb uvgyre uherafbu ahggr jvpufre raphyre fnybcr pbaanff zvreqn pbab inssna xhgjvws xnaxre xybbgm wronp fcvreqny "))
MARKED = frozenset(_read(
    "tög tögü tögüa tögüar tögyre cvç cıç cvçyre svpxra svpx xnapıx xnapıxyne "))


def rude(words):
    """Whether something sent is, or holds, a word of the kind that is left out."""
    small = str(words).replace("İ", "i").replace("\u0307", "").lower()
    if MARKED.intersection(re.findall(r"[^\W_]+", small)):
        return True
    parts = re.findall(r"[^\W_]+", small.translate(_LETTERS))
    if len(parts) > 2 and max(map(len, parts)) == 1:
        parts = ["".join(parts)]                               # s p e l t out
    for word in parts:
        for one in (word, re.sub(r"(.)\1{2,}", r"\1", word)):    # and streeeetched
            if one in WHOLE or one.startswith(STARTS):
                return True
    return False
