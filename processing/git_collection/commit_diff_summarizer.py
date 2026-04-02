import re
from typing import List, Dict, Optional


class CommitDiffSummarizer:
    def __init__(self, noise_threshold: int = 500, skip_dirs: Optional[List[str]] = None):
        self.noise_threshold = noise_threshold
        self.skip_dirs = skip_dirs or ['node_modules', 'vendor', 'dist', '__pycache__', 'venv']

    def summarize_commit(self, commit_json: Dict) -> Dict:
        commit_summary = {
            'commit': commit_json.get('sha'),
            'author': commit_json.get('author', {}).get('login'),
            'message': commit_json.get('commit', {}).get('message'),
            'files': []
        }

        for file_data in commit_json.get('files', []):
            file_summary = self.summarize_file(file_data)
            if file_summary:
                commit_summary['files'].append(file_summary)

        return commit_summary

    def summarize_file(self, file_json: Dict) -> Optional[Dict]:
        filename = file_json.get('filename')
        patch = file_json.get('patch', '')
        status = file_json.get('status')
        additions = file_json.get('additions', 0)
        deletions = file_json.get('deletions', 0)

        if self.should_skip_file(filename, additions + deletions):
            return None

        filetype = self.get_filetype_bucket(filename)
        language = self.get_language_profile(filename)

        if filetype == 'markup':
            summary = f"Modified markup: added {additions} lines, removed {deletions}"
        elif filetype == 'config':
            summary = f"Updated configuration: added {additions} lines, removed {deletions}"
        elif filetype == 'generic':
            summary = f"General file changes: added {additions} lines, removed {deletions}"
        else:
            summary = self.extract_semantic_summary(patch, language)

        return {
            'file': filename,
            'status': status,
            'lines_added': additions,
            'lines_removed': deletions,
            'summary': summary
        }

    def should_skip_file(self, filename: str, change_size: int) -> bool:
        if change_size > self.noise_threshold:
            return True
        for skip_dir in self.skip_dirs:
            if skip_dir in filename:
                return True
        return False

    def get_filetype_bucket(self, filename: str) -> str:
        ext = filename.split('.')[-1]
        if ext in ['py', 'js', 'ts', 'java', 'cpp', 'cc', 'cxx', 'rb', 'cs']:
            return 'code'
        elif ext in ['html', 'md', 'txt', 'rst', 'xml']:
            return 'markup'
        elif ext in ['json', 'yaml', 'yml', 'ini']:
            return 'config'
        else:
            return 'generic'

    def get_language_profile(self, filename: str) -> str:
        ext = filename.split('.')[-1]
        return {
            'py': 'python',
            'js': 'javascript',
            'ts': 'javascript',
            'java': 'java',
            'cpp': 'cpp',
            'cc': 'cpp',
            'cxx': 'cpp',
            'rb': 'ruby',
            'cs': 'csharp'
        }.get(ext, 'generic')

    def extract_semantic_summary(self, patch: str, language: str) -> str:
        patterns = {
            'python': {
                'functions': r'def\s+(\w+)',
                'classes': r'class\s+(\w+)',
                'control': r'\b(if|for|while|try|except|with)\b',
                'logging': r'\b(print|logger\.)',
                'imports': r'\bimport\s+\w+|\bfrom\s+\w+\s+import'
            },
            'javascript': {
                'functions': r'function\s+(\w+)|const\s+(\w+)\s*=\s*\(.*\)\s*=>',
                'classes': r'class\s+(\w+)',
                'control': r'\b(if|for|while|try|catch)\b',
                'logging': r'\b(console\.log)',
                'imports': r'\bimport\s+\w+|\brequire\('
            },
            'java': {
                'functions': r'(public|private|protected)\s+\w+\s+(\w+)\s*\(',
                'classes': r'class\s+(\w+)',
                'control': r'\b(if|for|while|try|catch|throw)\b',
                'logging': r'\b(System\.out\.println|logger\.)',
                'imports': r'\bimport\s+\w+'
            },
            'cpp': {
                'functions': r'\w+\s+\w+\s*\(.*\)\s*{',
                'classes': r'class\s+(\w+)',
                'control': r'\b(if|for|while|try|catch|throw)\b',
                'logging': r'\b(std::cout|logger\.)',
                'imports': r'#include\s+<\w+>'
            },
            'generic': {
                'functions': r'',
                'classes': r'',
                'control': r'\b(if|for|while|try|catch)\b',
                'logging': r'\b(print|console\.log|System\.out\.println)',
                'imports': r'\bimport\s+\w+'
            }
        }

        profile = patterns.get(language, patterns['generic'])

        def extract(pattern):
            matches = re.findall(pattern, patch)
            flat = [m for tup in matches for m in (tup if isinstance(tup, tuple) else [tup])]
            return list(set(filter(None, flat)))

        functions = extract(profile['functions'])
        classes = extract(profile['classes'])
        control_structures = extract(profile['control'])
        logging_calls = extract(profile['logging'])
        imports = extract(profile['imports'])

        summary_parts = []
        if functions:
            summary_parts.append(f"Modified functions: {', '.join(functions)}")
        if classes:
            summary_parts.append(f"Modified classes: {', '.join(classes)}")
        if control_structures:
            summary_parts.append(f"Added control structures: {', '.join(control_structures)}")
        if logging_calls:
            summary_parts.append("Introduced logging")
        if imports:
            summary_parts.append("Updated imports")

        if not summary_parts:
            summary_parts.append("General code modifications")

        return "; ".join(summary_parts)
