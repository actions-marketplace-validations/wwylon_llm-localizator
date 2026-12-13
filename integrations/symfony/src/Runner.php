<?php

namespace LlmLocalizator\Symfony;

use Symfony\Component\Console\Output\OutputInterface;
use Symfony\Component\Process\Process;

/**
 * Runs the llm-localizator CLI in the project folder and streams its output.
 * Arguments go as an array, never through a shell string.
 */
class Runner
{
    public function __construct(
        private string $binary,
        private int $timeout,
        private string $projectDir,
    ) {
    }

    /** @param list<string> $args */
    public function run(array $args, OutputInterface $output): int
    {
        $process = new Process(array_merge([$this->binary], $args), $this->projectDir, null, null, $this->timeout);
        $code = $process->run(function (string $type, string $buffer) use ($output): void {
            $output->write($buffer, false, OutputInterface::OUTPUT_RAW);
        });
        if ($code === 127) {
            $output->writeln('<error>llm-localizator was not found. Install it with: pipx install llm_localizator</error>');
        }

        return $code;
    }
}
