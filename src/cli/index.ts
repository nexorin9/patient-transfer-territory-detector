/**
 * CLI entry point for Patient Transfer Territory Detector
 *
 * 患者流转"领地保护"行为检测器
 * Detects territorial behavior patterns in patient transfers between hospital departments
 */

import { Command } from 'commander';
import chalk from 'chalk';
import { spawn } from 'child_process';
import { existsSync } from 'fs-extra';
import path from 'path';

// Get project root directory
const PROJECT_ROOT = path.resolve(__dirname, '..', '..');
const PYTHON_SRC_DIR = path.join(PROJECT_ROOT, 'src', 'python');

/**
 * Execute Python script and stream output
 */
function runPythonScript(scriptPath: string, args: string[] = []): Promise<void> {
  return new Promise((resolve, reject) => {
    const childProcess = spawn('python', [scriptPath, ...args], {
      cwd: PROJECT_ROOT,
      env: process.env,
      stdio: ['pipe', 'pipe', 'pipe']
    });

    childProcess.stdout.on('data', (data: Buffer) => {
      process.stdout.write(data);
    });

    childProcess.stderr.on('data', (data: Buffer) => {
      process.stderr.write(chalk.yellow(data.toString()));
    });

    childProcess.on('close', (code: number) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`Python script exited with code ${code}`));
      }
    });

    childProcess.on('error', reject);
  });
}

/**
 * Execute Python module via -m flag
 */
function runPythonModule(moduleName: string, args: string[] = []): Promise<void> {
  return new Promise((resolve, reject) => {
    const childProcess = spawn('python', ['-m', moduleName, ...args], {
      cwd: PROJECT_ROOT,
      env: process.env,
      stdio: ['pipe', 'pipe', 'pipe']
    });

    childProcess.stdout.on('data', (data: Buffer) => {
      process.stdout.write(data);
    });

    childProcess.stderr.on('data', (data: Buffer) => {
      process.stderr.write(chalk.yellow(data.toString()));
    });

    childProcess.on('close', (code: number) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`Python module exited with code ${code}`));
      }
    });

    childProcess.on('error', reject);
  });
}

const program = new Command();

program
  .name('patient-transfer-territory')
  .description('患者流转"领地保护"行为检测器\nPatient Transfer Territory Detector - Analyze territorial behavior in patient transfers')
  .version('1.0.0');

// ============================================
// analyze 子命令 - 运行完整分析
// ============================================
program
  .command('analyze')
  .description('运行全量分析，输出领地保护报告')
  .option('-i, --input <path>', '数据目录路径（包含 transfers.csv 和 consultations.csv）')
  .option('-o, --output <path>', '输出文件路径（JSON格式）')
  .option('-f, --format <format>', '输出格式 (json, text)', 'text')
  .option('--no-sample', '不使用示例数据，直接分析指定数据')
  .option('-v, --verbose', '详细输出')
  .action(async (options) => {
    console.log(chalk.blue('🔍 开始患者流转"领地保护"分析...\n'));

    // 检查Python环境
    try {
      spawn('python', ['--version'], { stdio: 'pipe' }).on('close', (code) => {
        if (code !== 0) {
          console.error(chalk.red('❌ 错误: 未找到Python环境'));
          process.exit(1);
        }
      });
    } catch {
      console.error(chalk.red('❌ 错误: 未找到Python环境'));
      process.exit(1);
    }

    const dataDir = options.input || path.join(PROJECT_ROOT, 'data');
    const __main__Path = path.join(PYTHON_SRC_DIR, '__main__.py');

    if (!existsSync(__main__Path)) {
      console.error(chalk.red('❌ 错误: Python分析模块不存在'));
      process.exit(1);
    }

    // 构建参数
    const args: string[] = ['analyze'];
    if (options.input) args.push('--data-dir', options.input);
    if (options.output) args.push('--output', options.output);
    if (options.format) args.push('--format', options.format);
    if (options.verbose) args.push('--verbose');

    try {
      await runPythonScript(__main__Path, args);
      console.log(chalk.green('\n✅ 分析完成！'));
    } catch (error: any) {
      console.error(chalk.red('\n❌ 分析失败:'), error.message);
      process.exit(1);
    }
  });

// ============================================
// graph 子命令 - 输出流转拓扑图
// ============================================
program
  .command('graph')
  .description('输出科室流转拓扑图可视化（ASCII或JSON）')
  .option('-i, --input <path>', '数据目录路径')
  .option('-o, --output <path>', '输出文件路径')
  .option('-f, --format <format>', '输出格式 (ascii, json)', 'ascii')
  .option('--top-n <number>', '显示Top N科室', '10')
  .option('-v, --verbose', '详细输出')
  .action(async (options) => {
    console.log(chalk.blue('📈 生成流转拓扑图...\n'));

    const dataDir = options.input || path.join(PROJECT_ROOT, 'data');
    const __main__Path = path.join(PYTHON_SRC_DIR, '__main__.py');

    if (!existsSync(__main__Path)) {
      console.error(chalk.red('❌ 错误: Python分析模块不存在'));
      process.exit(1);
    }

    const args: string[] = ['graph'];
    if (options.input) args.push('--data-dir', options.input);
    if (options.output) args.push('--output', options.output);
    if (options.format) args.push('--format', options.format);
    if (options.topN) args.push('--top-n', options.topN);
    if (options.verbose) args.push('--verbose');

    try {
      await runPythonScript(__main__Path, args);
      console.log(chalk.green('\n✅ 拓扑图生成完成！'));
    } catch (error: any) {
      console.error(chalk.red('\n❌ 生成失败:'), error.message);
      process.exit(1);
    }
  });

// ============================================
// report 子命令 - 生成HTML报告
// ============================================
program
  .command('report')
  .description('生成HTML可视化报告')
  .option('-i, --input <path>', '数据目录路径')
  .option('-o, --output <path>', '输出HTML文件路径', 'output/report.html')
  .option('-v, --verbose', '详细输出')
  .action(async (options) => {
    console.log(chalk.blue('📄 生成HTML报告...\n'));

    const dataDir = options.input || path.join(PROJECT_ROOT, 'data');
    const outputFile = options.output || path.join(PROJECT_ROOT, 'output', 'report.html');
    const __main__Path = path.join(PYTHON_SRC_DIR, '__main__.py');

    if (!existsSync(__main__Path)) {
      console.error(chalk.red('❌ 错误: Python分析模块不存在'));
      process.exit(1);
    }

    const args: string[] = ['report'];
    if (options.input) args.push('--data-dir', options.input);
    args.push('--output', outputFile);
    if (options.verbose) args.push('--verbose');

    try {
      await runPythonScript(__main__Path, args);
      console.log(chalk.green(`\n✅ 报告已生成: ${outputFile}`));
    } catch (error: any) {
      console.error(chalk.red('\n❌ 报告生成失败:'), error.message);
      process.exit(1);
    }
  });

// ============================================
// generate-data 子命令 - 生成示例数据
// ============================================
program
  .command('generate-data')
  .description('生成示例数据（用于测试）')
  .option('-o, --output <path>', '输出目录', path.join(PROJECT_ROOT, 'data'))
  .option('-n, --num-transfers <number>', '转科记录数量', '500')
  .option('-c, --num-consultations <number>', '会诊记录数量', '200')
  .option('-v, --verbose', '详细输出')
  .action(async (options) => {
    console.log(chalk.blue('🔧 生成示例数据...\n'));

    const args: string[] = [];
    args.push('--output-dir', options.output);
    args.push('--n-transfers', options.numTransfers);
    args.push('--n-consultations', options.numConsultations);
    if (options.verbose) args.push('--verbose');

    try {
      // Use -m to run as module so relative imports work
      await runPythonModule('src.python.sample_data_generator', args);
      console.log(chalk.green(`\n✅ 示例数据已生成: ${options.output}`));
    } catch (error: any) {
      console.error(chalk.red('\n❌ 数据生成失败:'), error.message);
      process.exit(1);
    }
  });

// ============================================
// stats 子命令 - 快速统计
// ============================================
program
  .command('stats')
  .description('显示数据快速统计摘要')
  .option('-i, --input <path>', '数据目录路径')
  .option('--json', 'JSON格式输出')
  .action(async (options) => {
    const dataDir = options.input || path.join(PROJECT_ROOT, 'data');

    const transfersFile = path.join(dataDir, 'transfers.csv');
    const consultationsFile = path.join(dataDir, 'consultations.csv');

    if (!existsSync(transfersFile) || !existsSync(consultationsFile)) {
      console.log(chalk.yellow('⚠️  未找到数据文件，请先运行 generate-data 命令'));
      return;
    }

    const __main__Path = path.join(PYTHON_SRC_DIR, '__main__.py');

    if (!existsSync(__main__Path)) {
      console.error(chalk.red('❌ 错误: Python分析模块不存在'));
      process.exit(1);
    }

    const args: string[] = ['stats'];
    if (options.input) args.push('--data-dir', options.input);
    if (options.json) args.push('--json');

    try {
      await runPythonScript(__main__Path, args);
    } catch (error: any) {
      console.error(chalk.red('❌ 统计失败:'), error.message);
      process.exit(1);
    }
  });

// 解析命令
program.parse(process.argv);

// 如果没有任何命令，显示帮助
if (!process.argv.slice(2).length) {
  program.outputHelp();
}
