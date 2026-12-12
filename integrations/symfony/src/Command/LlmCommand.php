<?php

namespace LlmLocalizator\Symfony\Command;

use LlmLocalizator\Symfony\Runner;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputArgument;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;

/** `php bin/console llm -- <any llm-localizator arguments>`, for everything without its own command. */
class LlmCommand extends Command
{
    public function __construct(private Runner $runner)
    {
        parent::__construct('llm');
    }

    protected function configure(): void
    {
        $this->setDescription('Run any llm-localizator command in this project')
            ->addArgument('args', InputArgument::IS_ARRAY, 'Arguments for llm-localizator; put them after "--"');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        return $this->runner->run(array_map('strval', (array) $input->getArgument('args')), $output);
    }
}
