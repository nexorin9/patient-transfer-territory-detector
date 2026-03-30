/**
 * Python Process Wrapper
 *
 * Encapsulates child_process calls to Python analysis engine with:
 * - JSON output parsing and display
 * - Progress display for long-running operations
 * - Comprehensive error handling
 * - Stream management
 */

import { spawn, SpawnOptions } from 'child_process';
import chalk from 'chalk';

export interface ProcessResult {
  success: boolean;
  stdout: string;
  stderr: string;
  exitCode: number | null;
  error?: string;
}

export interface ProgressEvent {
  phase: string;
  message: string;
  percentage?: number;
}

export interface PythonProcessOptions {
  cwd?: string;
  env?: NodeJS.ProcessEnv;
  timeout?: number;
  onProgress?: (event: ProgressEvent) => void;
}

/**
 * Parse progress updates from Python stdout
 */
function parseProgressLine(line: string): ProgressEvent | null {
  // Look for patterns like "[PROGRESS] 50% - Loading data..."
  const progressMatch = line.match(/\[PROGRESS\]\s*(\d+)%?\s*[-:]\s*(.+)/i);
  if (progressMatch) {
    return {
      percentage: parseInt(progressMatch[1], 10),
      message: progressMatch[2].trim(),
      phase: 'in_progress'
    };
  }

  // Look for patterns like "[PHASE] Loading data..."
  const phaseMatch = line.match(/\[PHASE\]\s*(.+)/i);
  if (phaseMatch) {
    return {
      phase: phaseMatch[1].trim(),
      message: phaseMatch[1].trim()
    };
  }

  // Look for patterns like "Step 1/4: Loading data..."
  const stepMatch = line.match(/Step\s*(\d+)\/(\d+):\s*(.+)/i);
  if (stepMatch) {
    const current = parseInt(stepMatch[1], 10);
    const total = parseInt(stepMatch[2], 10);
    return {
      phase: `Step ${current} of ${total}`,
      message: stepMatch[3].trim(),
      percentage: Math.round((current / total) * 100)
    };
  }

  return null;
}

/**
 * Execute a Python script and return the result
 */
export async function runPythonScript(
  scriptPath: string,
  args: string[] = [],
  options: PythonProcessOptions = {}
): Promise<ProcessResult> {
  const {
    cwd = process.cwd(),
    env = process.env,
    timeout,
    onProgress
  } = options;

  return new Promise((resolve) => {
    let stdout = '';
    let stderr = '';
    let killed = false;

    const spawnOptions: SpawnOptions = {
      cwd,
      env,
      stdio: ['pipe', 'pipe', 'pipe']
    };

    const childProcess = spawn('python', [scriptPath, ...args], spawnOptions);

    // Set up timeout if specified
    const timeoutId = timeout ? setTimeout(() => {
      killed = true;
      childProcess.kill('SIGTERM');
      resolve({
        success: false,
        stdout,
        stderr: stderr + `\n[TIMEOUT] Process exceeded ${timeout}ms`,
        exitCode: null,
        error: `Process timeout after ${timeout}ms`
      });
    }, timeout) : undefined;

    childProcess.stdout?.on('data', (data: Buffer) => {
      const text = data.toString();
      stdout += text;

      // Parse and report progress
      if (onProgress) {
        const lines = text.split('\n').filter(l => l.trim());
        for (const line of lines) {
          const progress = parseProgressLine(line);
          if (progress) {
            onProgress(progress);
          }
        }
      }

      // Also output to process stdout
      process.stdout.write(text);
    });

    childProcess.stderr?.on('data', (data: Buffer) => {
      const text = data.toString();
      stderr += text;
      process.stderr.write(chalk.yellow(text));
    });

    childProcess.on('close', (code: number | null) => {
      if (timeoutId) clearTimeout(timeoutId);

      resolve({
        success: code === 0,
        stdout,
        stderr,
        exitCode: code
      });
    });

    childProcess.on('error', (error: Error) => {
      if (timeoutId) clearTimeout(timeoutId);

      resolve({
        success: false,
        stdout,
        stderr,
        exitCode: null,
        error: error.message
      });
    });
  });
}

/**
 * Execute a Python module via -m flag
 */
export async function runPythonModule(
  moduleName: string,
  args: string[] = [],
  options: PythonProcessOptions = {}
): Promise<ProcessResult> {
  const {
    cwd = process.cwd(),
    env = process.env,
    timeout,
    onProgress
  } = options;

  return new Promise((resolve) => {
    let stdout = '';
    let stderr = '';
    let killed = false;

    const spawnOptions: SpawnOptions = {
      cwd,
      env,
      stdio: ['pipe', 'pipe', 'pipe']
    };

    const childProcess = spawn('python', ['-m', moduleName, ...args], spawnOptions);

    // Set up timeout if specified
    const timeoutId = timeout ? setTimeout(() => {
      killed = true;
      childProcess.kill('SIGTERM');
      resolve({
        success: false,
        stdout,
        stderr: stderr + `\n[TIMEOUT] Process exceeded ${timeout}ms`,
        exitCode: null,
        error: `Process timeout after ${timeout}ms`
      });
    }, timeout) : undefined;

    childProcess.stdout?.on('data', (data: Buffer) => {
      const text = data.toString();
      stdout += text;

      // Parse and report progress
      if (onProgress) {
        const lines = text.split('\n').filter(l => l.trim());
        for (const line of lines) {
          const progress = parseProgressLine(line);
          if (progress) {
            onProgress(progress);
          }
        }
      }

      process.stdout.write(text);
    });

    childProcess.stderr?.on('data', (data: Buffer) => {
      const text = data.toString();
      stderr += text;
      process.stderr.write(chalk.yellow(text));
    });

    childProcess.on('close', (code: number | null) => {
      if (timeoutId) clearTimeout(timeoutId);

      resolve({
        success: code === 0,
        stdout,
        stderr,
        exitCode: code
      });
    });

    childProcess.on('error', (error: Error) => {
      if (timeoutId) clearTimeout(timeoutId);

      resolve({
        success: false,
        stdout,
        stderr,
        exitCode: null,
        error: error.message
      });
    });
  });
}

/**
 * Parse JSON output from Python command
 */
export function parsePythonJsonOutput(stdout: string): any {
  // Try to find JSON in the output
  // First, try to find a JSON object (starts with { or [)
  const jsonStartMatch = stdout.match(/[\[{]/);
  if (!jsonStartMatch) {
    throw new Error('No JSON found in output');
  }

  const startIndex = jsonStartMatch.index!;

  try {
    // Handle multiple JSON objects by finding matching bracket
    const firstChar = stdout[startIndex];
    let endIndex = stdout.length;

    if (firstChar === '{') {
      // Find matching closing brace
      let depth = 0;
      let inString = false;
      let escaped = false;

      for (let i = startIndex; i < stdout.length; i++) {
        const char = stdout[i];

        if (escaped) {
          escaped = false;
          continue;
        }

        if (char === '\\' && inString) {
          escaped = true;
          continue;
        }

        if (char === '"' && !escaped) {
          inString = !inString;
          continue;
        }

        if (!inString) {
          if (char === '{') depth++;
          else if (char === '}') {
            depth--;
            if (depth === 0) {
              endIndex = i + 1;
              break;
            }
          }
        }
      }
    } else if (firstChar === '[') {
      // Find matching closing bracket
      let depth = 0;
      let inString = false;
      let escaped = false;

      for (let i = startIndex; i < stdout.length; i++) {
        const char = stdout[i];

        if (escaped) {
          escaped = false;
          continue;
        }

        if (char === '\\' && inString) {
          escaped = true;
          continue;
        }

        if (char === '"' && !escaped) {
          inString = !inString;
          continue;
        }

        if (!inString) {
          if (char === '[') depth++;
          else if (char === ']') {
            depth--;
            if (depth === 0) {
              endIndex = i + 1;
              break;
            }
          }
        }
      }
    }

    const jsonStr = stdout.substring(startIndex, endIndex);
    return JSON.parse(jsonStr);
  } catch (e) {
    throw new Error(`Failed to parse JSON output: ${(e as Error).message}`);
  }
}

/**
 * Create a progress reporter with callbacks
 */
export class ProgressReporter {
  private currentPhase: string = '';
  private onProgress?: (event: ProgressEvent) => void;

  constructor(onProgress?: (event: ProgressEvent) => void) {
    this.onProgress = onProgress;
  }

  report(phase: string, message: string, percentage?: number): void {
    this.currentPhase = phase;
    if (this.onProgress) {
      this.onProgress({ phase, message, percentage });
    }
  }

  reportStart(phase: string): void {
    this.report(phase, `Starting ${phase}...`, 0);
  }

  reportProgress(phase: string, message: string, percentage: number): void {
    this.report(phase, message, percentage);
  }

  reportComplete(phase: string): void {
    this.report(phase, `Completed ${phase}`, 100);
  }
}

/**
 * Execute Python with progress display
 */
export async function runPythonWithProgress(
  scriptPath: string,
  args: string[],
  options: PythonProcessOptions = {}
): Promise<{ result: ProcessResult; data?: any }> {
  const progressEvents: ProgressEvent[] = [];
  const reporter = new ProgressReporter((event) => {
    progressEvents.push(event);
    if (options.onProgress) {
      options.onProgress(event);
    }
  });

  reporter.reportStart('Python Execution');

  try {
    const result = await runPythonScript(scriptPath, args, {
      ...options,
      onProgress: (event) => {
        reporter.reportProgress(event.phase, event.message, event.percentage || 0);
      }
    });

    if (!result.success) {
      reporter.reportComplete('Python Execution');
      return { result };
    }

    // Try to parse JSON if output format indicates it
    let data: any = undefined;
    if (args.includes('--format') && args.includes('json')) {
      try {
        data = parsePythonJsonOutput(result.stdout);
      } catch {
        // JSON parsing failed, but we still have the raw output
      }
    }

    reporter.reportComplete('Python Execution');
    return { result, data };
  } catch (error: any) {
    reporter.reportComplete('Python Execution');
    return {
      result: {
        success: false,
        stdout: '',
        stderr: error.message,
        exitCode: null,
        error: error.message
      }
    };
  }
}

/**
 * Check if Python is available
 */
export async function checkPythonAvailability(): Promise<{ available: boolean; version?: string }> {
  return new Promise((resolve) => {
    const childProcess = spawn('python', ['--version'], {
      stdio: ['pipe', 'pipe', 'pipe']
    });

    let stdout = '';
    let stderr = '';

    childProcess.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    childProcess.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    childProcess.on('close', (code) => {
      if (code === 0) {
        // Python 3.x outputs version to stdout
        const versionMatch = stdout.match(/Python\s+(\d+\.\d+\.\d+)/);
        resolve({
          available: true,
          version: versionMatch ? versionMatch[1] : stdout.trim()
        });
      } else {
        // Try python3
        const childProcess3 = spawn('python3', ['--version'], {
          stdio: ['pipe', 'pipe', 'pipe']
        });

        let stdout3 = '';

        childProcess3.stdout?.on('data', (data: Buffer) => {
          stdout3 += data.toString();
        });

        childProcess3.on('close', (code3) => {
          if (code3 === 0) {
            const versionMatch = stdout3.match(/Python\s+(\d+\.\d+\.\d+)/);
            resolve({
              available: true,
              version: versionMatch ? versionMatch[1] : stdout3.trim()
            });
          } else {
            resolve({ available: false });
          }
        });

        childProcess3.on('error', () => {
          resolve({ available: false });
        });
      }
    });

    childProcess.on('error', () => {
      resolve({ available: false });
    });
  });
}

/**
 * Validate Python environment has required modules
 */
export async function validatePythonModules(requiredModules: string[]): Promise<{
  valid: boolean;
  missing: string[];
}> {
  return new Promise((resolve) => {
    const checkCode = requiredModules.map(m => `import ${m.split('.')[0]}`).join('; ');
    const childProcess = spawn('python', ['-c', checkCode], {
      stdio: ['pipe', 'pipe', 'pipe']
    });

    childProcess.on('close', (code) => {
      if (code === 0) {
        resolve({ valid: true, missing: [] });
      } else {
        // Try to identify which modules are missing
        const missing = requiredModules.filter(m => {
          // This is a heuristic - we can't precisely tell which one failed
          return true;
        });
        resolve({ valid: false, missing: requiredModules });
      }
    });

    childProcess.on('error', () => {
      resolve({ valid: false, missing: requiredModules });
    });
  });
}
