"""CMMC 2.0 — Level 1 (17 practices / FAR 52.204-21) and Level 2 (110 requirements / NIST SP 800-171 Rev 2).

Point values follow the DoD Assessment Methodology (NIST SP 800-171 DoD Assessment, v1.2.1):
a perfect score is 110; each unimplemented requirement deducts its point value (1, 3 or 5).
SC.L2-3.13.11 and IA.L2-3.5.3 carry a reduced deduction (3) for partial implementation.
CA.L2-3.12.4 (the SSP) has no point value: without an SSP the assessment cannot be scored.

Verify weights against the current DoD Assessment Methodology before submitting an SPRS score.
"""

# (family code, family name, [(nist id, practice title, requirement text, points)])
_L2_FAMILIES = [
    ("AC", "Access Control", [
        ("3.1.1", "Authorized Access Control", "Limit system access to authorized users, processes acting on behalf of authorized users, and devices (including other systems).", 5),
        ("3.1.2", "Transaction & Function Control", "Limit system access to the types of transactions and functions that authorized users are permitted to execute.", 5),
        ("3.1.3", "Control CUI Flow", "Control the flow of CUI in accordance with approved authorizations.", 1),
        ("3.1.4", "Separation of Duties", "Separate the duties of individuals to reduce the risk of malevolent activity without collusion.", 1),
        ("3.1.5", "Least Privilege", "Employ the principle of least privilege, including for specific security functions and privileged accounts.", 3),
        ("3.1.6", "Non-Privileged Account Use", "Use non-privileged accounts or roles when accessing nonsecurity functions.", 1),
        ("3.1.7", "Privileged Functions", "Prevent non-privileged users from executing privileged functions and capture the execution of such functions in audit logs.", 1),
        ("3.1.8", "Unsuccessful Logon Attempts", "Limit unsuccessful logon attempts.", 1),
        ("3.1.9", "Privacy & Security Notices", "Provide privacy and security notices consistent with applicable CUI rules.", 1),
        ("3.1.10", "Session Lock", "Use session lock with pattern-hiding displays to prevent access and viewing of data after a period of inactivity.", 1),
        ("3.1.11", "Session Termination", "Terminate (automatically) a user session after a defined condition.", 1),
        ("3.1.12", "Control Remote Access", "Monitor and control remote access sessions.", 5),
        ("3.1.13", "Remote Access Confidentiality", "Employ cryptographic mechanisms to protect the confidentiality of remote access sessions.", 5),
        ("3.1.14", "Remote Access Routing", "Route remote access via managed access control points.", 1),
        ("3.1.15", "Privileged Remote Access", "Authorize remote execution of privileged commands and remote access to security-relevant information.", 1),
        ("3.1.16", "Wireless Access Authorization", "Authorize wireless access prior to allowing such connections.", 5),
        ("3.1.17", "Wireless Access Protection", "Protect wireless access using authentication and encryption.", 5),
        ("3.1.18", "Mobile Device Connection", "Control connection of mobile devices.", 5),
        ("3.1.19", "Encrypt CUI on Mobile", "Encrypt CUI on mobile devices and mobile computing platforms.", 3),
        ("3.1.20", "External Connections", "Verify and control/limit connections to and use of external systems.", 1),
        ("3.1.21", "Portable Storage Use", "Limit use of portable storage devices on external systems.", 1),
        ("3.1.22", "Control Public Information", "Control CUI posted or processed on publicly accessible systems.", 1),
    ]),
    ("AT", "Awareness and Training", [
        ("3.2.1", "Role-Based Risk Awareness", "Ensure that managers, systems administrators, and users of organizational systems are made aware of the security risks associated with their activities and of the applicable policies, standards, and procedures related to the security of those systems.", 5),
        ("3.2.2", "Role-Based Training", "Ensure that personnel are trained to carry out their assigned information security-related duties and responsibilities.", 5),
        ("3.2.3", "Insider Threat Awareness", "Provide security awareness training on recognizing and reporting potential indicators of insider threat.", 1),
    ]),
    ("AU", "Audit and Accountability", [
        ("3.3.1", "System Auditing", "Create and retain system audit logs and records to the extent needed to enable the monitoring, analysis, investigation, and reporting of unlawful or unauthorized system activity.", 5),
        ("3.3.2", "User Accountability", "Ensure that the actions of individual system users can be uniquely traced to those users, so they can be held accountable for their actions.", 3),
        ("3.3.3", "Event Review", "Review and update logged events.", 1),
        ("3.3.4", "Audit Failure Alerting", "Alert in the event of an audit logging process failure.", 1),
        ("3.3.5", "Audit Correlation", "Correlate audit record review, analysis, and reporting processes for investigation and response to indications of unlawful, unauthorized, suspicious, or unusual activity.", 5),
        ("3.3.6", "Reduction & Reporting", "Provide audit record reduction and report generation to support on-demand analysis and reporting.", 1),
        ("3.3.7", "Authoritative Time Source", "Provide a system capability that compares and synchronizes internal system clocks with an authoritative source to generate time stamps for audit records.", 1),
        ("3.3.8", "Audit Protection", "Protect audit information and audit logging tools from unauthorized access, modification, and deletion.", 1),
        ("3.3.9", "Audit Management", "Limit management of audit logging functionality to a subset of privileged users.", 1),
    ]),
    ("CM", "Configuration Management", [
        ("3.4.1", "System Baselining", "Establish and maintain baseline configurations and inventories of organizational systems (including hardware, software, firmware, and documentation) throughout the respective system development life cycles.", 5),
        ("3.4.2", "Security Configuration Enforcement", "Establish and enforce security configuration settings for information technology products employed in organizational systems.", 5),
        ("3.4.3", "System Change Management", "Track, review, approve or disapprove, and log changes to organizational systems.", 1),
        ("3.4.4", "Security Impact Analysis", "Analyze the security impact of changes prior to implementation.", 1),
        ("3.4.5", "Access Restrictions for Change", "Define, document, approve, and enforce physical and logical access restrictions associated with changes to organizational systems.", 5),
        ("3.4.6", "Least Functionality", "Employ the principle of least functionality by configuring organizational systems to provide only essential capabilities.", 5),
        ("3.4.7", "Nonessential Functionality", "Restrict, disable, or prevent the use of nonessential programs, functions, ports, protocols, and services.", 5),
        ("3.4.8", "Application Execution Policy", "Apply deny-by-exception (blacklisting) policy to prevent the use of unauthorized software or deny-all, permit-by-exception (whitelisting) policy to allow the execution of authorized software.", 5),
        ("3.4.9", "User-Installed Software", "Control and monitor user-installed software.", 1),
    ]),
    ("IA", "Identification and Authentication", [
        ("3.5.1", "Identification", "Identify system users, processes acting on behalf of users, and devices.", 5),
        ("3.5.2", "Authentication", "Authenticate (or verify) the identities of users, processes, or devices, as a prerequisite to allowing access to organizational systems.", 5),
        ("3.5.3", "Multifactor Authentication", "Use multifactor authentication for local and network access to privileged accounts and for network access to non-privileged accounts.", 5),
        ("3.5.4", "Replay-Resistant Authentication", "Employ replay-resistant authentication mechanisms for network access to privileged and non-privileged accounts.", 1),
        ("3.5.5", "Identifier Reuse", "Prevent reuse of identifiers for a defined period.", 1),
        ("3.5.6", "Identifier Handling", "Disable identifiers after a defined period of inactivity.", 1),
        ("3.5.7", "Password Complexity", "Enforce a minimum password complexity and change of characters when new passwords are created.", 1),
        ("3.5.8", "Password Reuse", "Prohibit password reuse for a specified number of generations.", 1),
        ("3.5.9", "Temporary Passwords", "Allow temporary password use for system logons with an immediate change to a permanent password.", 1),
        ("3.5.10", "Cryptographically-Protected Passwords", "Store and transmit only cryptographically-protected passwords.", 5),
        ("3.5.11", "Obscure Feedback", "Obscure feedback of authentication information.", 1),
    ]),
    ("IR", "Incident Response", [
        ("3.6.1", "Incident Handling", "Establish an operational incident-handling capability for organizational systems that includes preparation, detection, analysis, containment, recovery, and user response activities.", 5),
        ("3.6.2", "Incident Reporting", "Track, document, and report incidents to designated officials and/or authorities both internal and external to the organization.", 5),
        ("3.6.3", "Incident Response Testing", "Test the organizational incident response capability.", 1),
    ]),
    ("MA", "Maintenance", [
        ("3.7.1", "Perform Maintenance", "Perform maintenance on organizational systems.", 3),
        ("3.7.2", "System Maintenance Control", "Provide controls on the tools, techniques, mechanisms, and personnel used to conduct system maintenance.", 5),
        ("3.7.3", "Equipment Sanitization", "Ensure equipment removed for off-site maintenance is sanitized of any CUI.", 1),
        ("3.7.4", "Media Inspection", "Check media containing diagnostic and test programs for malicious code before the media are used in organizational systems.", 3),
        ("3.7.5", "Nonlocal Maintenance", "Require multifactor authentication to establish nonlocal maintenance sessions via external network connections and terminate such connections when nonlocal maintenance is complete.", 5),
        ("3.7.6", "Maintenance Personnel", "Supervise the maintenance activities of maintenance personnel without required access authorization.", 1),
    ]),
    ("MP", "Media Protection", [
        ("3.8.1", "Media Protection", "Protect (i.e., physically control and securely store) system media containing CUI, both paper and digital.", 3),
        ("3.8.2", "Media Access", "Limit access to CUI on system media to authorized users.", 3),
        ("3.8.3", "Media Disposal", "Sanitize or destroy system media containing CUI before disposal or release for reuse.", 5),
        ("3.8.4", "Media Markings", "Mark media with necessary CUI markings and distribution limitations.", 1),
        ("3.8.5", "Media Accountability", "Control access to media containing CUI and maintain accountability for media during transport outside of controlled areas.", 1),
        ("3.8.6", "Portable Storage Encryption", "Implement cryptographic mechanisms to protect the confidentiality of CUI stored on digital media during transport unless otherwise protected by alternative physical safeguards.", 1),
        ("3.8.7", "Removable Media", "Control the use of removable media on system components.", 5),
        ("3.8.8", "Shared Media", "Prohibit the use of portable storage devices when such devices have no identifiable owner.", 3),
        ("3.8.9", "Protect Backups", "Protect the confidentiality of backup CUI at storage locations.", 1),
    ]),
    ("PS", "Personnel Security", [
        ("3.9.1", "Screen Individuals", "Screen individuals prior to authorizing access to organizational systems containing CUI.", 3),
        ("3.9.2", "Personnel Actions", "Ensure that organizational systems containing CUI are protected during and after personnel actions such as terminations and transfers.", 5),
    ]),
    ("PE", "Physical Protection", [
        ("3.10.1", "Limit Physical Access", "Limit physical access to organizational systems, equipment, and the respective operating environments to authorized individuals.", 5),
        ("3.10.2", "Monitor Facility", "Protect and monitor the physical facility and support infrastructure for organizational systems.", 5),
        ("3.10.3", "Escort Visitors", "Escort visitors and monitor visitor activity.", 1),
        ("3.10.4", "Physical Access Logs", "Maintain audit logs of physical access.", 1),
        ("3.10.5", "Manage Physical Access", "Control and manage physical access devices.", 1),
        ("3.10.6", "Alternative Work Sites", "Enforce safeguarding measures for CUI at alternate work sites.", 1),
    ]),
    ("RA", "Risk Assessment", [
        ("3.11.1", "Risk Assessments", "Periodically assess the risk to organizational operations (including mission, functions, image, or reputation), organizational assets, and individuals, resulting from the operation of organizational systems and the associated processing, storage, or transmission of CUI.", 3),
        ("3.11.2", "Vulnerability Scan", "Scan for vulnerabilities in organizational systems and applications periodically and when new vulnerabilities affecting those systems and applications are identified.", 5),
        ("3.11.3", "Vulnerability Remediation", "Remediate vulnerabilities in accordance with risk assessments.", 1),
    ]),
    ("CA", "Security Assessment", [
        ("3.12.1", "Security Control Assessment", "Periodically assess the security controls in organizational systems to determine if the controls are effective in their application.", 5),
        ("3.12.2", "Plan of Action", "Develop and implement plans of action designed to correct deficiencies and reduce or eliminate vulnerabilities in organizational systems.", 3),
        ("3.12.3", "Security Control Monitoring", "Monitor security controls on an ongoing basis to ensure the continued effectiveness of the controls.", 5),
        ("3.12.4", "System Security Plan", "Develop, document, and periodically update system security plans that describe system boundaries, system environments of operation, how security requirements are implemented, and the relationships with or connections to other systems.", 0),
    ]),
    ("SC", "System and Communications Protection", [
        ("3.13.1", "Boundary Protection", "Monitor, control, and protect communications (i.e., information transmitted or received by organizational systems) at the external boundaries and key internal boundaries of organizational systems.", 5),
        ("3.13.2", "Security Engineering", "Employ architectural designs, software development techniques, and systems engineering principles that promote effective information security within organizational systems.", 5),
        ("3.13.3", "Role Separation", "Separate user functionality from system management functionality.", 1),
        ("3.13.4", "Shared Resource Control", "Prevent unauthorized and unintended information transfer via shared system resources.", 1),
        ("3.13.5", "Public-Access System Separation", "Implement subnetworks for publicly accessible system components that are physically or logically separated from internal networks.", 5),
        ("3.13.6", "Network Communication by Exception", "Deny network communications traffic by default and allow network communications traffic by exception (i.e., deny all, permit by exception).", 5),
        ("3.13.7", "Split Tunneling", "Prevent remote devices from simultaneously establishing non-remote connections with organizational systems and communicating via some other connection to resources in external networks (i.e., split tunneling).", 1),
        ("3.13.8", "Data in Transit", "Implement cryptographic mechanisms to prevent unauthorized disclosure of CUI during transmission unless otherwise protected by alternative physical safeguards.", 3),
        ("3.13.9", "Connections Termination", "Terminate network connections associated with communications sessions at the end of the sessions or after a defined period of inactivity.", 1),
        ("3.13.10", "Key Management", "Establish and manage cryptographic keys for cryptography employed in organizational systems.", 1),
        ("3.13.11", "CUI Encryption", "Employ FIPS-validated cryptography when used to protect the confidentiality of CUI.", 5),
        ("3.13.12", "Collaborative Device Control", "Prohibit remote activation of collaborative computing devices and provide indication of devices in use to users present at the device.", 1),
        ("3.13.13", "Mobile Code", "Control and monitor the use of mobile code.", 1),
        ("3.13.14", "Voice over Internet Protocol", "Control and monitor the use of Voice over Internet Protocol (VoIP) technologies.", 1),
        ("3.13.15", "Communications Authenticity", "Protect the authenticity of communications sessions.", 5),
        ("3.13.16", "Data at Rest", "Protect the confidentiality of CUI at rest.", 1),
    ]),
    ("SI", "System and Information Integrity", [
        ("3.14.1", "Flaw Remediation", "Identify, report, and correct system flaws in a timely manner.", 5),
        ("3.14.2", "Malicious Code Protection", "Provide protection from malicious code at designated locations within organizational systems.", 5),
        ("3.14.3", "Security Alerts & Advisories", "Monitor system security alerts and advisories and take action in response.", 5),
        ("3.14.4", "Update Malicious Code Protection", "Update malicious code protection mechanisms when new releases are available.", 5),
        ("3.14.5", "System & File Scanning", "Perform periodic scans of organizational systems and real-time scans of files from external sources as files are downloaded, opened, or executed.", 3),
        ("3.14.6", "Monitor Communications for Attacks", "Monitor organizational systems, including inbound and outbound communications traffic, to detect attacks and indicators of potential attacks.", 5),
        ("3.14.7", "Identify Unauthorized Use", "Identify unauthorized use of organizational systems.", 3),
    ]),
]

# Level 1 = the 17 practices that implement the 15 safeguarding requirements of FAR 52.204-21(b)(1)
_L1_FAR_REFERENCE = {
    "3.1.1": "52.204-21(b)(1)(i)",
    "3.1.2": "52.204-21(b)(1)(ii)",
    "3.1.20": "52.204-21(b)(1)(iii)",
    "3.1.22": "52.204-21(b)(1)(iv)",
    "3.5.1": "52.204-21(b)(1)(v)",
    "3.5.2": "52.204-21(b)(1)(vi)",
    "3.8.3": "52.204-21(b)(1)(vii)",
    "3.10.1": "52.204-21(b)(1)(viii)",
    "3.10.3": "52.204-21(b)(1)(ix)",
    "3.10.4": "52.204-21(b)(1)(ix)",
    "3.10.5": "52.204-21(b)(1)(ix)",
    "3.13.1": "52.204-21(b)(1)(x)",
    "3.13.5": "52.204-21(b)(1)(xi)",
    "3.14.1": "52.204-21(b)(1)(xii)",
    "3.14.2": "52.204-21(b)(1)(xiii)",
    "3.14.4": "52.204-21(b)(1)(xiv)",
    "3.14.5": "52.204-21(b)(1)(xv)",
}

# Reduced deduction when a requirement is only partially implemented (DoD Assessment Methodology)
PARTIAL_DEDUCTION = {"3.5.3": 3, "3.13.11": 3}

# Requirements that may never be placed on a POA&M for a conditional Level 2 status (32 CFR 170.21)
POAM_PROHIBITED = {"3.1.20", "3.1.22", "3.10.3", "3.10.4", "3.10.5", "3.12.4"}

CMMC_L2_FRAMEWORK = {
    "name": "CMMC 2.0 Level 2",
    "version": "NIST SP 800-171 Rev. 2",
    "category": "Defense / CUI",
    "description": (
        "Cybersecurity Maturity Model Certification 2.0 Level 2 (Advanced): the 110 security requirements of "
        "NIST SP 800-171 Revision 2 for protecting Controlled Unclassified Information (CUI). "
        "Scored with the DoD Assessment Methodology (SPRS, max 110)."
    ),
    "domains": [],
}

CMMC_L1_FRAMEWORK = {
    "name": "CMMC 2.0 Level 1",
    "version": "FAR 52.204-21",
    "category": "Defense / FCI",
    "description": (
        "Cybersecurity Maturity Model Certification 2.0 Level 1 (Foundational): 17 practices that implement the "
        "15 basic safeguarding requirements of FAR 52.204-21 for Federal Contract Information (FCI). "
        "Annual self-assessment; all 17 practices must be MET and no POA&M is permitted."
    ),
    "domains": [],
}


def _build() -> None:
    for fam_order, (fam, fam_name, items) in enumerate(_L2_FAMILIES, start=1):
        l2_reqs, l1_reqs = [], []
        for order, (nist_id, title, text, points) in enumerate(items, start=1):
            base_meta = {
                "nist_id": nist_id,
                "family": fam,
                "partial_deduction": PARTIAL_DEDUCTION.get(nist_id),
                "poam_prohibited": nist_id in POAM_PROHIBITED,
            }
            l2_reqs.append({
                "code": f"{fam}.L2-{nist_id}",
                "title": title,
                "description": text,
                "sort_order": order,
                "point_value": points,
                "meta": {**base_meta, "cmmc_level": 2, "assessment_scored": points > 0},
                "objectives": [],
            })
            if nist_id in _L1_FAR_REFERENCE:
                l1_reqs.append({
                    "code": f"{fam}.L1-{nist_id}",
                    "title": title,
                    "description": text,
                    "sort_order": len(l1_reqs) + 1,
                    "point_value": None,
                    "meta": {**base_meta, "cmmc_level": 1, "far_reference": _L1_FAR_REFERENCE[nist_id],
                             "poam_prohibited": True},
                    "objectives": [],
                })
        desc = f"NIST SP 800-171 Rev. 2 family 3.{_family_number(fam)} — {fam_name}."
        CMMC_L2_FRAMEWORK["domains"].append(
            {"code": fam, "name": fam_name, "description": desc, "sort_order": fam_order, "requirements": l2_reqs}
        )
        if l1_reqs:
            CMMC_L1_FRAMEWORK["domains"].append(
                {"code": fam, "name": fam_name, "description": desc,
                 "sort_order": len(CMMC_L1_FRAMEWORK["domains"]) + 1, "requirements": l1_reqs}
            )


def _family_number(fam: str) -> str:
    return {"AC": "1", "AT": "2", "AU": "3", "CM": "4", "IA": "5", "IR": "6", "MA": "7", "MP": "8",
            "PS": "9", "PE": "10", "RA": "11", "CA": "12", "SC": "13", "SI": "14"}[fam]


_build()


async def seed_cmmc_frameworks(db):
    from seeds.loader import load_framework

    await load_framework(db, CMMC_L1_FRAMEWORK)
    await load_framework(db, CMMC_L2_FRAMEWORK)
