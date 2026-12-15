#!/usr/bin/env python3
"""
Post-Tool Validation Hook for platform-soql-query skill.

This hook runs AFTER Write or Edit tool completes and provides validation
feedback for SOQL files (*.soql).

Runs static SOQL validation (syntax, best practices). It does not connect
to an org; for a live query plan see references/cli-commands.md.

Hook Input (stdin): JSON with tool_input and tool_response
Hook Output (stdout): JSON with optional output message

This hook is ADVISORY - it provides feedback but does not block operations.
"""

import sys
import os
import json
import re

# Fields indexed by default on every object that has them. LastModifiedDate
# is not in this list; SystemModstamp is the indexed audit timestamp.
# Source: Apex Developer Guide, "Working with Very Large SOQL Queries".
INDEXED_FIELDS = ['Id', 'Name', 'OwnerId', 'CreatedDate', 'SystemModstamp', 'RecordTypeId']

_ID_CHECKSUM_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ012345'
_ID_CANDIDATE = re.compile(r'[a-zA-Z0-9]{15}(?:[a-zA-Z0-9]{3})?')


def split_soql(content: str) -> tuple:
    """
    Separate SOQL text into code and string literals.

    Comments (--, // and /* */) are dropped and each single-quoted literal is
    replaced by '' in the returned code, so checks on the code never see
    comment markers, brackets, keywords or operators that sit inside a
    string. A backslash escapes the next character inside a literal.

    Returns:
        (code, literals) where literals holds the raw text of each literal
    """
    code = []
    literals = []
    i = 0
    n = len(content)
    while i < n:
        ch = content[i]
        nxt = content[i + 1] if i + 1 < n else ''
        if ch == "'":
            j = i + 1
            value = []
            while j < n and content[j] != "'":
                if content[j] == '\\' and j + 1 < n:
                    value.append(content[j:j + 2])
                    j += 2
                    continue
                value.append(content[j])
                j += 1
            literals.append(''.join(value))
            code.append("''")
            i = j + 1
        elif (ch == '-' and nxt == '-') or (ch == '/' and nxt == '/'):
            end = content.find('\n', i)
            i = n if end == -1 else end
        elif ch == '/' and nxt == '*':
            end = content.find('*/', i + 2)
            code.append(' ')
            i = n if end == -1 else end + 2
        else:
            code.append(ch)
            i += 1
    return ''.join(code), literals


def looks_like_record_id(value: str) -> bool:
    """
    True when a string literal has the shape of a Salesforce record ID.

    IDs are base-62 and 15 or 18 characters long. To avoid flagging ordinary
    words of the same length (for example 'Telecommunications'):
    - the value must contain at least one digit (record IDs in practice do,
      for example in the key prefix or record number; words do not), and
    - an 18-character value must end with the 3-character suffix that
      encodes the capitalization of its first 15 characters.

    This is a heuristic: a 15-character alphanumeric value with a digit,
    such as a product code, is still reported.
    """
    if not _ID_CANDIDATE.fullmatch(value) or not any(c.isdigit() for c in value):
        return False
    if len(value) == 15:
        return True
    suffix = ''
    for start in range(0, 15, 5):
        bits = 0
        for offset, char in enumerate(value[start:start + 5]):
            if 'A' <= char <= 'Z':
                bits |= 1 << offset
        suffix += _ID_CHECKSUM_CHARS[bits]
    return value[15:] == suffix


def validate_soql_file(file_path: str) -> dict:
    """
    Validate a .soql file with static analysis.

    Args:
        file_path: Path to .soql file

    Returns:
        dict with validation results and output message
    """
    output_parts = []
    file_name = os.path.basename(file_path)
    issues = []
    recommendations = []

    try:
        # Read file content
        with open(file_path, 'r') as f:
            content = f.read()

        if not content.strip():
            return {"continue": True}

        # ═══════════════════════════════════════════════════════════════════
        # PHASE 1: Static SOQL Validation
        # ═══════════════════════════════════════════════════════════════════
        static_result = validate_soql_static(content)
        issues.extend(static_result.get('issues', []))
        recommendations.extend(static_result.get('recommendations', []))

        # ═══════════════════════════════════════════════════════════════════
        # PHASE 2: Format Output
        # ═══════════════════════════════════════════════════════════════════
        output_parts.append("")
        output_parts.append(f"🔍 SOQL Validation: {file_name}")
        output_parts.append("═" * 55)

        # Static analysis summary
        if static_result.get('has_where_clause'):
            output_parts.append("✅ Has WHERE clause")
        else:
            output_parts.append("⚠️ Missing WHERE clause")

        if static_result.get('has_limit'):
            output_parts.append("✅ Has LIMIT clause")
        else:
            output_parts.append("⚠️ Missing LIMIT clause")

        if static_result.get('has_hardcoded_ids'):
            output_parts.append("⚠️ Contains hardcoded IDs")

        # Issues
        if issues:
            output_parts.append("")
            output_parts.append(f"⚠️ Issues ({len(issues)}):")
            severity_icons = {
                'CRITICAL': '🔴', 'HIGH': '🟠', 'MODERATE': '🟡',
                'WARNING': '⚠️', 'LOW': '🔵', 'INFO': 'ℹ️'
            }
            for issue in issues[:5]:
                icon = severity_icons.get(issue.get('severity', 'INFO'), 'ℹ️')
                source = f"[{issue.get('source', '')}]" if issue.get('source') else ""
                output_parts.append(f"   {icon} {source} {issue.get('message', '')[:60]}")

        # Recommendations
        unique_recs = list(dict.fromkeys(recommendations))  # Remove duplicates
        if unique_recs:
            output_parts.append("")
            output_parts.append("💡 Recommendations:")
            for rec in unique_recs[:5]:
                output_parts.append(f"   • {rec[:65]}")

        output_parts.append("═" * 55)

        return {
            "continue": True,
            "output": "\n".join(output_parts)
        }

    except Exception as e:
        return {
            "continue": True,
            "output": f"⚠️ SOQL validation error: {e}"
        }


def validate_soql_static(content: str) -> dict:
    """
    Perform static validation on SOQL content.

    Args:
        content: SOQL query string

    Returns:
        dict with validation flags and issues
    """
    result = {
        'is_valid': True,
        'has_where_clause': False,
        'has_limit': False,
        'has_order_by': False,
        'has_hardcoded_ids': False,
        'uses_indexed_fields': False,
        'issues': [],
        'recommendations': []
    }

    # Remove comments and blank out string literals
    clean, literals = split_soql(content)

    # Check for WHERE clause
    result['has_where_clause'] = bool(re.search(r'\bWHERE\b', clean, re.IGNORECASE))

    # Check for LIMIT
    result['has_limit'] = bool(re.search(r'\bLIMIT\s+(?:\d+|:\s*\w+)', clean, re.IGNORECASE))

    # Check for ORDER BY
    result['has_order_by'] = bool(re.search(r'\bORDER\s+BY\b', clean, re.IGNORECASE))

    # Check for hardcoded IDs in string literals
    result['has_hardcoded_ids'] = any(looks_like_record_id(value) for value in literals)

    # Check for indexed fields in WHERE
    where_match = re.search(r'\bWHERE\b(.*?)(?:\bORDER\b|\bGROUP\b|\bLIMIT\b|$)', clean, re.IGNORECASE | re.DOTALL)
    if where_match:
        where_clause = where_match.group(1)
        for field in INDEXED_FIELDS:
            if re.search(rf'\b{field}\b', where_clause, re.IGNORECASE):
                result['uses_indexed_fields'] = True
                break

    # Syntax validation
    # Check for SELECT without FROM
    if re.search(r'\bSELECT\b', clean, re.IGNORECASE):
        if not re.search(r'\bFROM\b', clean, re.IGNORECASE):
            result['issues'].append({
                'severity': 'HIGH',
                'message': 'SELECT statement missing FROM clause'
            })
            result['is_valid'] = False

    # Check for SELECT *
    if re.search(r'\bSELECT\s+\*', clean, re.IGNORECASE):
        result['issues'].append({
            'severity': 'HIGH',
            'message': 'SELECT * is not valid in SOQL - specify field names'
        })
        result['is_valid'] = False

    # Check for == instead of =
    if re.search(r'==', clean):
        result['issues'].append({
            'severity': 'HIGH',
            'message': 'Invalid operator "==" - use "=" in SOQL'
        })

    # Check for unbalanced parentheses
    if clean.count('(') != clean.count(')'):
        result['issues'].append({
            'severity': 'HIGH',
            'message': 'Unbalanced parentheses'
        })

    # Add recommendations
    if not result['has_where_clause']:
        result['recommendations'].append('Add WHERE clause for better query selectivity')

    if not result['has_limit']:
        result['recommendations'].append('Add LIMIT clause to prevent large result sets')

    if result['has_hardcoded_ids']:
        result['recommendations'].append('Avoid hardcoded IDs - use bind variables instead')

    if result['has_where_clause'] and not result['uses_indexed_fields']:
        result['recommendations'].append('Add an indexed field (Id, Name, CreatedDate) to WHERE for better performance')

    return result


def main():
    """
    Main hook entry point.

    Reads hook input from stdin, validates SOQL files.
    """
    try:
        # Read hook input from stdin
        hook_input = json.load(sys.stdin)

        # Extract file path from tool input
        tool_input = hook_input.get("tool_input", {})
        file_path = tool_input.get("file_path", "")

        # Check if operation was successful
        tool_response = hook_input.get("tool_response", {})
        if not tool_response.get("success", True):
            print(json.dumps({"continue": True}))
            return 0

        # Only validate .soql files
        result = {"continue": True}

        if file_path.lower().endswith(".soql"):
            result = validate_soql_file(file_path)

        # Output result
        print(json.dumps(result))
        return 0

    except json.JSONDecodeError:
        print(json.dumps({"continue": True}))
        return 0
    except Exception as e:
        print(json.dumps({
            "continue": True,
            "output": f"⚠️ Hook error: {e}"
        }))
        return 0


if __name__ == "__main__":
    sys.exit(main())
