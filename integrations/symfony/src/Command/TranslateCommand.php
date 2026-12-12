<?php

namespace LlmLocalizator\Symfony\Command;

use LlmLocalizator\Symfony\Runner;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Input\InputOption;
use Symfony\Component\Console\Output\OutputInterface;

class TranslateCommand extends Command
{
    public function __construct(private Runner $runner)
    {
        parent::__construct('llm:translate');
    }

    protected function configure(): void
    {
        $this->setDescription('Translate missing and changed strings with the configured model')
            ->addOption('locale', null, InputOption::VALUE_REQUIRED | InputOption::VALUE_IS_ARRAY, 'Only these languages')
            ->addOption('dry-run', null, InputOption::VALUE_NONE, 'Show what would be translated');
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        $args = ['translate'];
        $locales = array_map('strval', (array) $input->getOption('locale'));
        if ($locales) {
            array_push($args, '--locales', implode(',', $locales));
        }
        if ($input->getOption('dry-run')) {
            $args[] = '--dry-run';
        }

        return $this->runner->run($args, $output);
    }
}
