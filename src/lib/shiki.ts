/**
 * Map simulator languages not natively bundled in Shiki (e.g., spice, netlist, ads)
 * to a compatible grammar so builds emit zero unknown-language warnings.
 */
export function mapShikiLang(lang: string): string {
  const normalized = lang.toLowerCase().trim();
  if (normalized === 'spice' || normalized === 'ngspice' || normalized === 'ads' || normalized === 'netlist') {
    return 'ini';
  }
  if (normalized === 'veriloga' || normalized === 'verilog-a' || normalized === 'va') {
    return 'verilog';
  }
  return normalized;
}
