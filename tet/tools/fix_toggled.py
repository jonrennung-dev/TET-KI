with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'r', encoding='utf-8', errors='replace') as f:
    lines = f.readlines()

# Find _on_cluster_toggled and replace the whole method
for i, line in enumerate(lines):
    if 'def _on_cluster_toggled' in line:
        method_start = i
        # Find the end of this method - look for the next 'def' at class level
        for j in range(i+1, len(lines)):
            # End at next method definition or end of class
            if lines[j].startswith('    def _') and j > i + 3:
                method_end = j
                break
            # Also end at main function
            if 'def main' in lines[j] and j > i + 3:
                method_end = j
                break
        else:
            method_end = len(lines)
        
        # Replace the method with the fixed version
        # The fixed method just does rebuild and status update
        new_method = [
            '    def _on_cluster_toggled(self, cluster_id: str, visible: bool) -> None:\n',
            '        self.canvas._rebuild()\n',
            '        self._update_status(f\"Cluster {\"eingeblendet\" if visible else \"ausgeblendet\"}\")\n',
            '\n',
            '\n'
        ]
        
        # Replace lines[method_start:method_end] with new_method
        lines[method_start:method_end] = new_method
        print(f'Replaced _on_cluster_toggled method at line {method_start+1}')
        break

with open('C:\\Users\\jan\\tet\\ui\\graph_window.py', 'w', encoding='utf-8', errors='replace') as f:
    f.writelines(lines)
print('Done fixing _on_cluster_toggled')