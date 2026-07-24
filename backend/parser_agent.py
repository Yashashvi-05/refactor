import os
from pydantic import BaseModel
from typing import List, Dict, Any

try:
    from tree_sitter import Language, Parser
    import tree_sitter_python as tspython
    import tree_sitter_javascript as tsjavascript
    import tree_sitter_typescript as tstypescript
    
    PY_LANGUAGE = Language(tspython.language())
    JS_LANGUAGE = Language(tsjavascript.language())
    TS_LANGUAGE = Language(tstypescript.language_typescript())
except ImportError:
    PY_LANGUAGE = None
    JS_LANGUAGE = None
    TS_LANGUAGE = None

class FileStructure(BaseModel):
    filepath: str
    classes: List[str]
    functions: List[str]
    imports: List[str]
    syntax_errors: int = 0

class ParsedStructure(BaseModel):
    files: List[FileStructure]
    dependency_graph: Dict[str, List[str]]

class ParserAgent:
    def _get_language(self, filepath: str):
        ext = os.path.splitext(filepath)[1].lower()
        if ext == ".py":
            return PY_LANGUAGE, "python"
        elif ext == ".js":
            return JS_LANGUAGE, "javascript"
        elif ext in [".ts", ".tsx"]:
            return TS_LANGUAGE, "typescript"
        return None, None

    def _extract_python(self, root_node, source_bytes) -> tuple:
        classes = []
        functions = []
        imports = []
        
        def traverse(node):
            if node.type == 'class_definition':
                name_node = node.child_by_field_name('name')
                if name_node:
                    classes.append(source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8'))
            elif node.type == 'function_definition':
                name_node = node.child_by_field_name('name')
                if name_node:
                    functions.append(source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8'))
            elif node.type in ['import_statement', 'import_from_statement']:
                imports.append(source_bytes[node.start_byte:node.end_byte].decode('utf8').strip())
            
            for child in node.children:
                traverse(child)

        traverse(root_node)
        return classes, functions, imports

    def _extract_js_ts(self, root_node, source_bytes) -> tuple:
        classes = []
        functions = []
        imports = []
        
        def traverse(node):
            if node.type == 'class_declaration':
                name_node = node.child_by_field_name('name')
                if name_node:
                    classes.append(source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8'))
            elif node.type in ['function_declaration', 'method_definition']:
                name_node = node.child_by_field_name('name')
                if name_node:
                    functions.append(source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8'))
            elif node.type == 'import_statement':
                imports.append(source_bytes[node.start_byte:node.end_byte].decode('utf8').strip())
            
            for child in node.children:
                traverse(child)
                
        traverse(root_node)
        return classes, functions, imports

    def parse_file(self, filepath: str) -> FileStructure:
        lang, lang_name = self._get_language(filepath)
        if not lang:
            return None
            
        try:
            # Depending on tree_sitter version, Parser initialization varies.
            # Usually: parser = Parser(lang) in latest versions.
            parser = Parser(lang)
        except TypeError:
            # Fallback for older tree_sitter versions
            parser = Parser()
            parser.set_language(lang)
        
        with open(filepath, 'rb') as f:
            source_bytes = f.read()
            
        tree = parser.parse(source_bytes)
        
        if lang_name == "python":
            classes, functions, imports = self._extract_python(tree.root_node, source_bytes)
        else:
            classes, functions, imports = self._extract_js_ts(tree.root_node, source_bytes)
            
        syntax_errors = 0
        queue = [tree.root_node]
        while queue:
            node = queue.pop(0)
            if node.type == 'ERROR' or node.is_missing:
                syntax_errors += 1
            queue.extend(node.children)
            
        return FileStructure(
            filepath=filepath,
            classes=classes,
            functions=functions,
            imports=imports,
            syntax_errors=syntax_errors
        )

    def analyze_directory(self, root_dir: str) -> ParsedStructure:
        # Handling exclusions (MVP feature)
        ignore_dirs = {'.git', 'node_modules', 'venv', 'env', '__pycache__', 'dist', 'build', 'vendor'}
        
        structures = []
        for root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            for file in files:
                if file.endswith(('.py', '.js', '.ts', '.tsx')):
                    full_path = os.path.join(root, file)
                    file_struct = self.parse_file(full_path)
                    if file_struct:
                        structures.append(file_struct)
                        
        dependency_graph = { s.filepath: s.imports for s in structures }
        
        return ParsedStructure(
            files=structures,
            dependency_graph=dependency_graph
        )
