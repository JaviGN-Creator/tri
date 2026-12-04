"""Amazon.es product pages: price, Buy Box, other sellers, content, ratings and recent reviews per ASIN.

Reads only what any visitor sees on https://www.amazon.es/dp/<ASIN>, slowly, in a real browser, and stops the
run as soon as Amazon shows a captcha (never solved or bypassed). Meant to run on a computer in Spain:
from data-centre IPs (cloud, GitHub Actions) Amazon answers with a captcha after one or two pages.
"""
