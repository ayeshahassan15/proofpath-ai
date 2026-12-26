"""Limits that apply while the Gemini key is on Google's free plan (GEMINI_PLAN=free, the default).

From the Gemini API terms (ai.google.dev/gemini-api/terms, checked 2026-12-26):
- free-plan content is used to improve Google's products and may be read by people, and personal information must
  not be sent: so uploaded files, CVs above all, never reach Gemini;
- people in the EEA, the UK and Switzerland may only be served with the paid plan: so Gemini is off for them.

The country is the one the learner gave in their profile. Only the countries below are served, so a missing or
unknown country means no AI. The list leaves out the EEA, UK and Switzerland, territories tied to them, and countries
where Google does not offer the Gemini API (ai.google.dev/gemini-api/docs/available-regions).
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings

SERVED_COUNTRIES = """
Albania; Algeria; American Samoa; Andorra; Angola; Anguilla; Antarctica; Antigua & Barbuda; Argentina;
Armenia; Aruba; Australia; Azerbaijan; Bahamas; Bahrain; Bangladesh; Barbados; Belize; Benin; Bermuda;
Bhutan; Bolivia; Bosnia & Herzegovina; Botswana; Brazil; British Indian Ocean Territory; British Virgin
Islands; Brunei; Burkina Faso; Burundi; Cambodia; Cameroon; Canada; Cape Verde; Caribbean Netherlands;
Cayman Islands; Central African Republic; Chad; Chile; Christmas Island; Cocos (Keeling) Islands; Colombia;
Comoros; Congo - Brazzaville; Congo - Kinshasa; Cook Islands; Costa Rica; Curaçao; Côte d’Ivoire; Djibouti;
Dominica; Dominican Republic; Ecuador; Egypt; El Salvador; Equatorial Guinea; Eritrea; Eswatini; Ethiopia;
Falkland Islands; Faroe Islands; Fiji; French Southern Territories; Gabon; Gambia; Georgia; Ghana;
Greenland; Grenada; Guam; Guatemala; Guinea; Guinea-Bissau; Guyana; Haiti; Heard & McDonald Islands;
Honduras; India; Indonesia; Iraq; Israel; Jamaica; Japan; Jordan; Kazakhstan; Kenya; Kiribati; Kuwait;
Kyrgyzstan; Laos; Lebanon; Lesotho; Liberia; Libya; Madagascar; Malawi; Malaysia; Maldives; Mali; Marshall
Islands; Mauritania; Mauritius; Mexico; Micronesia; Moldova; Monaco; Mongolia; Montenegro; Montserrat;
Morocco; Mozambique; Namibia; Nauru; Nepal; New Caledonia; New Zealand; Nicaragua; Niger; Nigeria; Niue;
Norfolk Island; North Macedonia; Northern Mariana Islands; Oman; Pakistan; Palau; Palestinian Territories;
Panama; Papua New Guinea; Paraguay; Peru; Philippines; Pitcairn Islands; Puerto Rico; Qatar; Rwanda; Samoa;
San Marino; Saudi Arabia; Senegal; Serbia; Seychelles; Sierra Leone; Singapore; Sint Maarten; Solomon
Islands; Somalia; South Africa; South Georgia & South Sandwich Islands; South Korea; South Sudan; Sri Lanka;
St. Helena; St. Kitts & Nevis; St. Lucia; St. Vincent & Grenadines; Sudan; Suriname; São Tomé & Príncipe;
Taiwan; Tajikistan; Tanzania; Thailand; Timor-Leste; Togo; Tokelau; Tonga; Trinidad & Tobago; Tunisia;
Turkmenistan; Turks & Caicos Islands; Tuvalu; Türkiye; U.S. Outlying Islands; U.S. Virgin Islands; Uganda;
Ukraine; United Arab Emirates; United States; Uruguay; Uzbekistan; Vanuatu; Vatican City; Venezuela;
Vietnam; Western Sahara; Yemen; Zambia; Zimbabwe
"""
_SERVED = {" ".join(name.split()).casefold() for name in SERVED_COUNTRIES.split(";")}


def active() -> bool:
    return get_settings().gemini_plan == "free"


def country_block(db: Session | None, user_id: uuid.UUID | None) -> str | None:
    """Why Gemini may not be used for this person: "no_country", "country" or None when it may."""
    if not active() or user_id is None:  # without a user there is no personal content (tests, evaluations)
        return None
    if db is None:
        return "no_country"
    from app.models import UserProfile

    country = db.scalar(select(UserProfile.country).where(UserProfile.user_id == user_id))
    if not (country or "").strip():
        return "no_country"
    return None if " ".join(country.split()).casefold() in _SERVED else "country"
