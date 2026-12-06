# Sources

Sources behind the market and cost statements in `REPORT.md` (section 1) and the presentation. Pricing figures are third-party estimates gathered in December 2026. Vendors quote privately; none of these are official prices.

## Enterprise IAM pricing (third-party estimates)

| Vendor | Figure used | Source |
|---|---|---|
| SailPoint | $60 to $90 list, $30 to $55 negotiated, per identity per year | [VendorBenchmark: SailPoint pricing](https://vendorbenchmark.com/vendors/sailpoint-pricing) |
| SailPoint | Contracts $21,086 to $528,594 per year, median $109,835 (Vendr data, as reported) | [C1: SailPoint pricing guide](https://www.c1.ai/guides/sailpoint-pricing) |
| Ping Identity | PingOne for Workforce $3 (Essential) and $6 (Plus) per user per month, 5,000-user minimum; PingFederate quote-only | [Ciphers Security: Ping Identity pricing](https://cipherssecurity.com/ping-identity-pricing/), [PingOne and PingFederate review](https://oktavsentra.com/idp/ping-identity), [Vendr: Ping Identity](https://www.vendr.com/marketplace/ping-identity) |
| CyberArk | AWS Marketplace: 25 Privilege Cloud users, $44,712 for 12 months | [The IT Lead: PAM software](https://theitlead.com/blog/privileged-access-management-software/) |
| CyberArk | Median deal $32,018 per year (Vendr data, as reported) | [Ciphers Security: CyberArk pricing guide](https://cipherssecurity.com/cyberark-pricing-guide-2026-pam-cost/) |
| IAM consulting | $100 to $200 per hour; $5,000+ project minimums (self-reported profiles) | [Clutch: Idenhaus](https://clutch.co/profile/idenhaus), [Clutch: Atricore](https://clutch.co/profile/atricore) |

## Reviewer-reported drawbacks of enterprise IAM tools

[Top 10 Best IAM Tools – Identity Access Management (Pros Cons)](https://infrasos.com/top-10-best-iam-tools-identity-access-management/), InfraSOS (Edyta Wisniowska). **Vendor-published:** InfraSOS ranks its own product in the list, and the pros and cons are not attributed to named reviewers. It is cited for the drawbacks it reports about other vendors' tools, not as independent evaluation.

| Tool | Drawback reported (quoted) |
|---|---|
| Ping Identity | "Only focuses on Enterprise level companies. It is not appropriate for smaller networks." |
| Microsoft Azure identity (Entra ID) | "It needs expert maintenance and management that excludes SMBs." |
| Oracle Identity Cloud Service | "It's quite expensive to buy the license for small businesses." |
| SailPoint IdentityIQ | "Requires a considerable amount of customization to get it to work." "Does not scale well for large environments or when data is not 100% clean." |
| CyberArk | "It has a lot of hardware/software requirements for initial setup, which might make roll out timeline little lengthy." |
| Okta | "One time integration effort is high for the initial setup." |
| InfraSOS (AD and Microsoft 365 reporting) | "Only provides reporting via our SaaS portal at the moment." |

Other tools in the list: Twingate, Cisco Duo Security, JumpCloud.

Related posts from the same site (background reading, not cited for claims):
1. [Top 10 Best Threat Intelligence Tools Platforms (Pros and Cons)](https://infrasos.com/top-10-best-threat-intelligence-tools-platforms/)
2. [Top 10 Best SIEM Tools for Cyber Attack Monitoring (Pros Cons)](https://infrasos.com/top-10-best-siem-tools-for-cyber-attack-monitoring/)
3. [Top 25 Best Kali Linux Penetration Testing Tools (Pros and Cons)](https://infrasos.com/top-25-best-kali-linux-penetration-testing-tools/)
4. [Top 10 Best Threat Hunting Tools in Cyber Security (Pros Cons)](https://infrasos.com/top-10-best-threat-hunting-tools-in-cyber-security/)
5. [SOAR vs SIEM – What's the Difference? (Pros and Cons)](https://infrasos.com/soar-vs-siem-whats-the-difference/)

## Practitioner perspective

The author has hands-on experience with the platforms above (Twingate, Ping Identity, InfraSOS, SailPoint IdentityIQ, Cisco Duo, JumpCloud, Oracle Identity Cloud Service, Okta, Microsoft Azure identity, CyberArk) and with Delinea Secret Server.

## Course readings cited in the report

- Cemri et al., "Why Do Multi-Agent LLM Systems Fail?", NeurIPS 2025. Failure taxonomy used in REPORT.md section 5.
- Zhang et al., "Agentic Context Engineering," ICLR 2026. Feedback-loop sketch in REPORT.md section 6.
- Shankar et al., "Who Validates the Validators?", UIST 2024. Why LLM judges need checking against human judgment (REPORT.md section 4.2).
