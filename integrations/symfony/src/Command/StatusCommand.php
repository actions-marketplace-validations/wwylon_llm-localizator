<?php

namespace LlmLocalizator\Symfony\Command;

use LlmLocalizator\Symfony\Runner;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;

class StatusCommand extends Command
{
    public function __construct(private Runner $runner)
    {
        parent::__construct('llm:status');
    }

    protected function configure(): void
    {
        $this->setDescription('Translation coverage of translations/ per language')
            ->addOption('json', null, InputOption::VALUE_NONE, 'Machine-readable output');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        return $this->runner->run(array_merge(['status'], $input->getOption('json') ? ['--format', 'json'] : []), $output);
    }
}
