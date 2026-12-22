"""Approved-template messages. Only verified case facts fill the gaps; no free text.

The Twi is a DRAFT and must be checked by native speakers before any user sees it.
"""
from .models import cedis

WHAT = {
    "en": {"atm": "ATM withdrawal", "transfer": "transfer", "merchant": "payment"},
    "tw": {"atm": "sika a wopɛe sɛ woyi wɔ ATM so", "transfer": "sika a wode kɔmaa obi",
           "merchant": "sika a wode tuaa ade ho ka"},
}
T = {
    "en": {
        "checking": "Your GHS {amt} {what} on {when} does not look complete. We are already checking it. You do not need to visit a branch. Ref {ref}.",
        "refund_coming": "Your GHS {amt} {what} on {when} failed but your account was debited. We are working on your refund of GHS {due}. Ref {ref}.",
        "refunded": "GHS {due} is back in your account for the {what} that failed on {when}. Ref {ref}. You do not need to do anything.",
        "hold": "Your GHS {amt} {what} on {when} is on a temporary hold. It is not lost. We are watching it and will tell you when it clears. Ref {ref}.",
        "released": "The hold on your GHS {amt} {what} has ended and the money is back in your account. Ref {ref}.",
        "proof": "Good news: your GHS {amt} {what} on {when} DID go through, even if it showed failed. Please do not pay again. Proof of payment: {ref}.",
        "claim": "Your GHS {amt} {what} on {when} failed at another institution. We have claimed the money back for you. Ref {ref}. You do not need to call them.",
        "rejected": "We checked your GHS {amt} {what} on {when}. The records we have do not support a refund. To question this, ask for a person. Ref {ref}.",
        "footer": " GCB will never ask for your PIN.",
    },
    "tw": {
        "checking": "Wo {what}, GHS {amt}, {when} no, ɛte sɛ nea anwie yie. Yɛrehwehwɛ mu dedaw. Ɛho nhia sɛ woba bank. Ref {ref}.",
        "refund_coming": "Wo {what}, GHS {amt}, {when} no, anyɛ yie, nanso wɔayi sika no afi wo akontaa mu. Yɛreyɛ ho adwuma na yɛde GHS {due} asan ama wo. Ref {ref}.",
        "refunded": "Yɛde GHS {due} asan aba wo akontaa mu. Ɛfa {what} a anyɛ yie {when} no ho. Ref {ref}. Ɛho nhia sɛ woyɛ hwee.",
        "hold": "Wo {what}, GHS {amt}, {when} no, wɔakura mu kakra. Sika no nyerae. Yɛrehwɛ so, na sɛ ɛwie a yɛbɛka akyerɛ wo. Ref {ref}.",
        "released": "GHS {amt} a na wɔakura mu no asan aba wo akontaa mu. Ref {ref}.",
        "proof": "Asɛm pa: wo {what}, GHS {amt}, {when} no, akɔ yie, sɛ ɛkyerɛɛ sɛ anyɛ yie mpo a. Yɛsrɛ wo, ntua bio. Adanse: {ref}.",
        "claim": "Wo {what}, GHS {amt}, {when} no, anyɛ yie wɔ bank anaa adwumakuw foforo hɔ. Yɛabisa sɛ wɔmfa sika no nsan mmra ma wo. Ref {ref}.",
        "rejected": "Yɛahwɛ wo {what}, GHS {amt}, {when} no mu. Nsɛm a yɛwɔ no nkyerɛ sɛ ɛsɛ sɛ yɛsan de sika no ma wo. Sɛ wopɛ sɛ wo ne obi kasa a, ka kyerɛ yɛn. Ref {ref}.",
        "footer": " GCB remmisa wo PIN da.",
    },
}
def merchant_proof(debit, ref: str) -> str:
    return (f"Payment confirmed: GHS {cedis(debit.amount)} at {debit.terminal} on {debit.at:%d/%m %H:%M} DID go through, even if the terminal "
            f"showed failed. Bank reference {debit.ref}. Please do not charge the customer again. Ref {ref}.")


SHORT = str.maketrans({"ɛ": "e", "ɔ": "o", "Ɛ": "E", "Ɔ": "O", "₵": "S", "·": "-"})


def render(stage: str, lang: str, debit, ref: str, due: int = 0, channel: str = "whatsapp") -> str:
    out = T[lang][stage].format(amt=cedis(debit.amount), due=cedis(due or debit.amount), ref=ref,
                                what=WHAT[lang][debit.family], when=debit.at.strftime("%d/%m %H:%M")) + T[lang]["footer"]
    # Basic phones often cannot display ɛ and ɔ in SMS or USSD.
    return out.translate(SHORT) if channel in ("sms", "ussd") else out
